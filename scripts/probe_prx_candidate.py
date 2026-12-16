"""Phase 0 regex probe against the uploaded SAS fixture.

The default ``candidate`` engine is Python ``re`` and is validation-only.  The
``viewer`` engine uses the production ``prx_compat`` implementation. SAS CSV
supplies case metadata only; source values come from the independently read
SAS7BDAT fixture. ``--include-unsupported`` also emits the four profile
rejection cases so a corrected SAS run can be compared as a complete matrix.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

import pyreadstat

# Keep the validation script runnable directly from a checkout without
# requiring callers to set PYTHONPATH or install the package first.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from clinical_data_viewer.prx_compat import parse_prx_literal, prxmatch_position

_UNSUPPORTED_PROFILE_RESULTS = {
    "dynamic_pattern": (
        "dynamic_pattern",
        "V1 requires a literal PRX pattern",
    ),
    "unicode_property": (
        "unsupported_construct",
        "V1 profile has no verified Unicode property mapping",
    ),
    "perl_code": (
        "unsupported_construct",
        "Perl code execution is not accepted",
    ),
    "multiple_statement": (
        "multiple_statement",
        "Only one PRXMATCH expression is accepted",
    ),
}


def probe(
    sas_csv: Path,
    fixture: Path,
    output: Path,
    *,
    engine: str = "candidate",
    include_unsupported: bool = False,
) -> int:
    if engine not in {"candidate", "viewer"}:
        raise ValueError(f"Unknown probe engine: {engine}")
    source, metadata = pyreadstat.read_sas7bdat(
        str(fixture), output_format="dict", user_missing=True
    )
    if metadata.file_encoding.upper() not in {"ISO-8859-1", "LATIN1", "LATIN-1"}:
        raise ValueError(f"Expected LATIN1 fixture, got {metadata.file_encoding}")

    with sas_csv.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None:
            raise ValueError("SAS CSV has no header")
        fields = reader.fieldnames
        rows = list(reader)

    result = []
    for case in rows:
        original_id = int(case["raw_source_row_id"])
        source_ids = source["source_row_id"]
        matches = [
            index for index, value in enumerate(source_ids) if int(value) == original_id
        ]
        if len(matches) != 1:
            raise ValueError(f"Source row {original_id} is missing or duplicated")
        variable = case["variable_name"].lower()
        if variable not in source:
            raise ValueError(f"Unknown fixture variable {variable}")
        value = source[variable][matches[0]]
        if not isinstance(value, str):
            raise TypeError(f"Expected character variable {variable}")
        # SAS source_value is a fixed $80 field. pyreadstat trims stored padding.
        value = value.ljust(80)
        candidate = {field: "" for field in fields}
        for field in (
            "case_id",
            "source_row_id",
            "profile_version",
            "pattern_literal",
            "pattern_body",
            "modifiers",
            "variable_name",
            "declared_length",
            "source_state",
            "raw_source_row_id",
        ):
            candidate[field] = case[field]
        candidate.update(
            source_value_hex=value.encode("latin1").hex().upper(),
            source_value_byte_length="80",
            source_value_character_length="80",
        )
        if case["status"] != "valid":
            if not include_unsupported:
                continue  # Keep the historical valid-only probe mode.
            try:
                error_class, error_message = _UNSUPPORTED_PROFILE_RESULTS[
                    case["case_id"]
                ]
            except KeyError as error:
                raise ValueError(
                    f"No local V1 rejection mapping for {case['case_id']}"
                ) from error
            candidate.update(
                status="unsupported",
                error_class=error_class,
                error_message=error_message,
            )
            result.append(candidate)
            continue
        if engine == "viewer":
            position = prxmatch_position(
                parse_prx_literal(case["pattern_literal"]), value
            )
            matched = position > 0
        else:
            flags = 0
            for modifier, flag in (
                ("i", re.IGNORECASE),
                ("m", re.MULTILINE),
                ("s", re.DOTALL),
            ):
                if modifier in case["modifiers"]:
                    flags |= flag
            if set(case["modifiers"]) - set("ims"):
                raise ValueError(f"Unknown modifier for {case['case_id']}")
            match = re.search(case["pattern_body"], value, flags)
            position = match.start() + 1 if match else 0
            matched = match is not None
        candidate.update(
            prx_position=str(position),
            match_boolean="1" if matched else "0",
            not_re_boolean="0" if matched else "1",
            status="valid",
            error_class="",
        )
        result.append(candidate)

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(result)
    unsupported_count = sum(row["status"] != "valid" for row in rows)
    action = "included" if include_unsupported else "omitted"
    print(
        f"{engine} rows: {len(result)}; unsupported SAS cases {action}: {unsupported_count}"
    )
    return len(result)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sas", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--engine",
        choices=("candidate", "viewer"),
        default="candidate",
        help="candidate uses Python re; viewer uses the production prx_compat engine",
    )
    parser.add_argument(
        "--include-unsupported",
        action="store_true",
        help="emit rows for profile-rejected cases using the local V1 rejection map",
    )
    args = parser.parse_args()
    probe(
        args.sas,
        args.fixture,
        args.output,
        engine=args.engine,
        include_unsupported=args.include_unsupported,
    )


if __name__ == "__main__":
    main()
