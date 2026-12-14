#!/usr/bin/env python3
"""Prepare a synthetic Python-vs-SAS AE SOC/PT differential run.

The script deliberately writes only validation artifacts.  It does not run
SAS and it does not change Viewer production data.  The generated directory
contains XPT inputs, Python reference CSVs, generated SAS programs, and the
SAS output paths consumed by ``compare_ae_sas_differential.py``.

Example::

    python scripts/prepare_ae_sas_differential.py --output-dir /tmp/ae-diff

Open the generated ``same_universe.sas`` and ``population.sas`` in Base SAS,
run them, and then compare each SAS result with the corresponding expected
CSV using the companion comparator.
"""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
from collections.abc import Iterable
from contextlib import closing
from pathlib import Path

try:
    import pandas as pd
    import pyreadstat
except ImportError as error:  # pragma: no cover - exercised outside test envs
    raise SystemExit(
        "This validation helper requires pandas and pyreadstat in the project "
        "environment."
    ) from error

# Allow the helper to be invoked as ``python scripts/...`` from a checkout
# without requiring an editable package installation.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from clinical_data_viewer.ae_table import (
    AeTableConfig,
    AeTableDenominator,
    AeTableEngine,
)
from clinical_data_viewer.codegen.sas import SasAeTableGenerator
from clinical_data_viewer.domain import (
    DatasetHandle,
    DatasetMetadata,
    VariableMetadata,
)
from clinical_data_viewer.filter_engine import FilterEngine, quote_identifier
from clinical_data_viewer.table_artifacts import load_runtime_configuration
from clinical_data_viewer.temp_manager import TempManager

SOURCE_COLUMNS = ("USUBJID", "TRT01A", "AEBODSYS", "AEDECOD", "TRTEMFL")
POPULATION_COLUMNS = ("USUBJID", "TRT01A", "SAFFL")
SOURCE_ROWS = (
    ("S1", "Placebo", "GI", "Nausea", "Y"),
    ("S1", "Placebo", "GI", "Nausea", "Y"),  # duplicate PT record
    ("S1", "Placebo", "GI", "Headache", "Y"),
    ("S2", "Drug A", "GI", "Nausea", "Y"),
    ("S2", "Drug A", "GI", "Headache", "Y"),  # multiple PTs per subject
    ("S3", "Placebo", "Cardiac", "Dizziness", "Y"),
    ("S4", "Drug A", "Cardiac", "Dizziness", "Y"),
    ("S3", "Placebo", "Cardiac", "Fatigue", "Y"),
    ("S5", "Placebo", None, "Headache", "Y"),  # Uncoded SOC
    ("S6", "Drug A", "Cardiac", None, "Y"),  # Uncoded PT
    ("S7", "Placebo", "GI", "Nausea", "Y"),
    ("S7", "Placebo", "GI", "Headache", "Y"),
    ("S8", "Placebo", "GI", "Nausea", "Y"),
    ("S8", "Placebo", "GI", "Headache", "Y"),
    ("S9", "Drug A", "Cardiac", "Dizziness", "Y"),
    ("S10", "Placebo", "GI", "Nausea", "N"),  # independent AE filter
)
POPULATION_ROWS = (
    ("S1", "Placebo", "Y"),
    ("S3", "Placebo", "Y"),
    ("S5", "Placebo", "Y"),
    ("S7", "Placebo", "Y"),
    ("S8", "Placebo", "N"),  # independent population filter
    (None, "Drug A", "Y"),  # treatment level with zero valid subjects
    ("S9", "Drug A", "N"),
)


def _metadata(columns: Iterable[str]) -> tuple[VariableMetadata, ...]:
    return tuple(VariableMetadata(name, name, "character", 40, "") for name in columns)


def _write_sqlite_handle(
    root: Path,
    name: str,
    columns: tuple[str, ...],
    rows: tuple[tuple[object, ...], ...],
    source_path: Path,
) -> DatasetHandle:
    runtime = root / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    database_path = runtime / f"{name.lower()}.sqlite"
    definitions = ", ".join(f"{quote_identifier(column)} TEXT" for column in columns)
    with closing(sqlite3.connect(database_path)) as connection:
        connection.execute(
            f"CREATE TABLE dataset (_source_row INTEGER PRIMARY KEY, {definitions})"
        )
        quoted_columns = ", ".join(quote_identifier(column) for column in columns)
        placeholders = ", ".join("?" for _ in columns)
        connection.executemany(
            f"INSERT INTO dataset ({quoted_columns}) VALUES ({placeholders})", rows
        )
        connection.execute(
            "CREATE TABLE cache_info "
            "(cached_rows INTEGER,total_rows INTEGER,complete INTEGER)"
        )
        connection.execute(
            "INSERT INTO cache_info VALUES (?,?,1)", (len(rows), len(rows))
        )
        connection.commit()
    metadata = DatasetMetadata(name, len(rows), _metadata(columns))
    return DatasetHandle(
        source_path,
        source_path,
        database_path,
        metadata,
        len(rows),
        True,
    )


def _write_xpt(path: Path, table_name: str, columns: tuple[str, ...], rows) -> None:
    frame = pd.DataFrame(rows, columns=columns)
    labels = {column: column for column in columns}
    pyreadstat.write_xport(
        frame,
        str(path),
        table_name=table_name,
        column_labels=labels,
        file_format_version=5,
    )


def _configuration(source, population, denominator: str) -> AeTableConfig:
    source_filter_text = 'TRTEMFL = "Y"'
    source_filter = FilterEngine(source.metadata.variables).compile(source_filter_text)
    if denominator == "population":
        population_filter_text = 'SAFFL = "Y"'
        population_filter = FilterEngine(population.metadata.variables).compile(
            population_filter_text
        )
        denominator_config = AeTableDenominator(
            "population", population_filter, population_filter_text
        )
    else:
        denominator_config = AeTableDenominator()
    return AeTableConfig(
        "AEBODSYS",
        "AEDECOD",
        "TRT01A",
        dataset_filter=source_filter,
        dataset_filter_text=source_filter_text,
        denominator=denominator_config,
        include_any_ae=True,
        any_ae_label="Any AE",
        include_total=True,
        percent_digits=1,
        soc_missing_policy="uncoded",
        pt_missing_policy="uncoded",
    )


def _write_expected(result: DatasetHandle, path: Path, columns_path: Path) -> None:
    with closing(sqlite3.connect(result.database_path)) as connection:
        names = [
            row[1]
            for row in connection.execute("PRAGMA table_info(dataset)")
            if row[1] != "_source_row"
        ]
        rows = connection.execute(
            "SELECT "
            + ", ".join(quote_identifier(name) for name in names)
            + " FROM dataset ORDER BY _source_row"
        ).fetchall()
    public_names = {"ITEM": "item"}
    public_names.update(
        {name: f"col{index}" for index, name in enumerate(names[1:], 1)}
    )
    fieldnames = [public_names[name] for name in names]
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(fieldnames)
        for row in rows:
            writer.writerow("" if value is None else str(value) for value in row)

    with columns_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("varnum", "name", "label"))
        for index, (name, label) in enumerate(result.metadata.display_column_names, 1):
            writer.writerow((index, public_names.get(name, name.casefold()), label))


def _sas_string(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"


def _write_program(configuration: dict, output_dir: Path, scenario: str) -> None:
    generated = SasAeTableGenerator().generate(configuration)
    result_csv = output_dir / f"{scenario}_sas.csv"
    columns_csv = output_dir / f"{scenario}_sas_columns.csv"
    generated += f"""

/* Validation export: the generated public result and its treatment labels. */
proc export data=work.ae_soc_pt
    outfile={_sas_string(result_csv)}
    dbms=csv replace;
    putnames=yes;
run;
proc contents data=work.ae_soc_pt
    out=work._ae_soc_pt_columns(keep=varnum name label)
    noprint;
run;
proc export data=work._ae_soc_pt_columns
    outfile={_sas_string(columns_csv)}
    dbms=csv replace;
    putnames=yes;
run;
"""
    (output_dir / f"{scenario}.sas").write_text(generated, encoding="utf-8")


def prepare(output_dir: Path) -> None:
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    source_xpt = output_dir / "adae.xpt"
    population_xpt = output_dir / "adsl.xpt"
    _write_xpt(source_xpt, "ADAE", SOURCE_COLUMNS, SOURCE_ROWS)
    _write_xpt(population_xpt, "ADSL", POPULATION_COLUMNS, POPULATION_ROWS)

    source = _write_sqlite_handle(
        output_dir, "ADAE", SOURCE_COLUMNS, SOURCE_ROWS, source_xpt
    )
    population = _write_sqlite_handle(
        output_dir, "ADSL", POPULATION_COLUMNS, POPULATION_ROWS, population_xpt
    )
    temp_manager = TempManager(output_dir / "viewer-temp")
    try:
        engine = AeTableEngine(temp_manager)
        for scenario, population_handle in (
            ("same_universe", None),
            ("population", population),
        ):
            config = _configuration(source, population, scenario)
            result = engine.run(source, config, population_handle)
            assembled = load_runtime_configuration(result.configuration_path)
            (output_dir / f"{scenario}_configuration.json").write_text(
                json.dumps(assembled, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            _write_expected(
                result,
                output_dir / f"{scenario}_expected.csv",
                output_dir / f"{scenario}_expected_columns.csv",
            )
            assembled["targets"]["sas"]["output_dataset"] = "work.ae_soc_pt"
            _write_program(assembled, output_dir, scenario)
    finally:
        temp_manager.cleanup()

    manifest = {
        "fixture": "ae_soc_pt_sas_differential_v1",
        "source": source_xpt.name,
        "population": population_xpt.name,
        "scenarios": ["same_universe", "population"],
        "source_rows": len(SOURCE_ROWS),
        "population_rows": len(POPULATION_ROWS),
        "real_sas_execution": "not run by this helper",
    }
    (output_dir / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Prepared AE SAS differential artifacts in {output_dir}")
    print("Run same_universe.sas and population.sas in Base SAS before comparing.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    prepare(args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
