from __future__ import annotations

import unittest
from pathlib import Path

VALIDATION_ROOT = Path(__file__).parents[1] / "validation_data" / "etfl"


class EtflValidationDataTests(unittest.TestCase):
    def test_pinned_etfl_corpus_has_expected_structure(self) -> None:
        self.assertTrue((VALIDATION_ROOT / "SOURCE.md").is_file())
        self.assertTrue((VALIDATION_ROOT / "LICENSE.siera").is_file())

        adam_files = sorted((VALIDATION_ROOT / "adam").rglob("*.xpt"))
        metadata_files = sorted((VALIDATION_ROOT / "metadata").glob("*.json"))
        reference_files = sorted((VALIDATION_ROOT / "reference").glob("*.json"))

        self.assertEqual(len(adam_files), 20)
        self.assertEqual(len(metadata_files), 12)
        self.assertEqual(len(reference_files), 12)
        self.assertTrue(
            (VALIDATION_ROOT / "adam" / "fda-ae-t06" / "adae.xpt").is_file()
        )
        self.assertTrue(
            (VALIDATION_ROOT / "metadata" / "fda-ae-t06-siera.json").is_file()
        )
        self.assertTrue(
            (VALIDATION_ROOT / "reference" / "fda-ae-t06-ard.json").is_file()
        )


if __name__ == "__main__":
    unittest.main()
