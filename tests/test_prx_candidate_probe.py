from __future__ import annotations

import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.compare_sas_prxmatch_validation import compare
from scripts.probe_prx_candidate import probe

ROOT = Path(__file__).resolve().parents[1]
SAS = ROOT / "docs/validation/sas_prxmatch_results.csv"
FIXTURE = ROOT / "docs/validation/sas_prxmatch_fixture.sas7bdat"
SAS_NEW = ROOT / "docs/validation/sas_prxmatch_results_new.csv"
FIXTURE_NEW = ROOT / "docs/validation/sas_prxmatch_fixture_new.sas7bdat"


class PrxCandidateProbeTests(unittest.TestCase):
    def test_probe_script_runs_directly_without_pythonpath(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "viewer.csv"
            completed = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "probe_prx_candidate.py"),
                    "--engine",
                    "viewer",
                    "--sas",
                    str(SAS),
                    "--fixture",
                    str(FIXTURE),
                    "--output",
                    str(output),
                ],
                cwd=Path("/tmp"),
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertIn("viewer rows: 450", completed.stdout)

    def test_latin1_valid_cases_match_sas_and_unsupported_remain_pending(self):
        with tempfile.TemporaryDirectory() as directory:
            candidate = Path(directory) / "candidate.csv"
            differences = Path(directory) / "differences.csv"
            self.assertEqual(probe(SAS, FIXTURE, candidate), 450)
            self.assertEqual(compare(SAS, candidate, differences), 1)
            with differences.open(newline="", encoding="utf-8") as stream:
                mismatches = list(csv.DictReader(stream))
            self.assertEqual(len(mismatches), 120)
            self.assertEqual({row["field"] for row in mismatches}, {"row"})
            self.assertEqual(
                {row["case_id"] for row in mismatches},
                {
                    "dynamic_pattern",
                    "unicode_property",
                    "perl_code",
                    "multiple_statement",
                },
            )
            with candidate.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            literal = next(
                row
                for row in rows
                if row["case_id"] == "literal" and row["source_row_id"] == "110"
            )
            self.assertEqual(literal["prx_position"], "7")

    def test_production_viewer_engine_matches_comparable_sas_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            viewer = Path(directory) / "viewer.csv"
            differences = Path(directory) / "differences.csv"
            self.assertEqual(probe(SAS, FIXTURE, viewer, engine="viewer"), 450)
            self.assertEqual(compare(SAS, viewer, differences), 1)
            with differences.open(newline="", encoding="utf-8") as stream:
                mismatches = list(csv.DictReader(stream))
            self.assertEqual(len(mismatches), 120)
            self.assertEqual({row["field"] for row in mismatches}, {"row"})

    def test_new_sas_run_matches_all_profile_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            viewer = Path(directory) / "viewer.csv"
            differences = Path(directory) / "differences.csv"
            self.assertEqual(
                probe(
                    SAS_NEW,
                    FIXTURE_NEW,
                    viewer,
                    engine="viewer",
                    include_unsupported=True,
                ),
                570,
            )
            self.assertEqual(compare(SAS_NEW, viewer, differences), 0)
            with viewer.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 570)
            self.assertEqual({row["status"] for row in rows}, {"valid", "unsupported"})


if __name__ == "__main__":
    unittest.main()
