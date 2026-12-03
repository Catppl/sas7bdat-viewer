from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SOURCE_ROOT))

from cdisc_rules_checker.rule_catalog import RuleCatalog


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build the local CORE ID to SDTMIG metadata catalog."
    )
    parser.add_argument("--core-python", type=Path, required=True)
    parser.add_argument("--core-script", type=Path, required=True)
    parser.add_argument("--cache-path", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rules-revision", required=True)
    parser.add_argument("--rules-sha256", default="")
    parser.add_argument(
        "--standard-version",
        action="append",
        dest="standard_versions",
        default=None,
    )
    return parser


def _list_rules(arguments: argparse.Namespace, version: str) -> list[dict]:
    command = [
        str(arguments.core_python),
        str(arguments.core_script),
        "list-rules",
        "--cache-path",
        str(arguments.cache_path),
        "--standard",
        "sdtmig",
        "--version",
        version,
    ]
    completed = subprocess.run(command, check=True, capture_output=True, text=True)
    payload = json.loads(completed.stdout)
    if not isinstance(payload, list):
        raise TypeError(f"CORE list-rules returned a non-list for SDTMIG {version}.")
    return [item for item in payload if isinstance(item, dict)]


def main() -> int:
    arguments = _parser().parse_args()
    entries = []
    standard_versions = arguments.standard_versions or ["3.2", "3.3", "3.4"]
    for version in dict.fromkeys(standard_versions):
        rules = _list_rules(arguments, version)
        catalog = RuleCatalog.from_rules(
            rules,
            standard="SDTMIG",
            standard_version=version,
            rules_revision=arguments.rules_revision,
            rules_sha256=arguments.rules_sha256,
        )
        entries.extend(catalog.entries)
    output = arguments.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            {"catalog_version": 1, "entries": [asdict(entry) for entry in entries]},
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(entries)} catalog entries to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
