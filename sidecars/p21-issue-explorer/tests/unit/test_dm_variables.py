from __future__ import annotations

import unittest

from p21_issue_explorer.report.dm_variables import (
    parse_dm_variables,
    parse_issue_dm_variables,
)


class DMVariableParserTests(unittest.TestCase):
    def test_parses_dm_references_in_first_seen_order_and_deduplicates_names(self) -> None:
        references = parse_dm_variables(
            (
                "STUDYID, DM:RFICDTC, DM:AGE, DM:RFICDTC",
                "USUBJID, dm:age, DM:SEX",
            )
        )
        self.assertEqual(
            [reference.source_name for reference in references],
            ["RFICDTC", "AGE", "SEX"],
        )
        self.assertEqual(
            [reference.output_name for reference in references],
            ["DM_RFICDTC", "DM_AGE", "DM_SEX"],
        )

    def test_issue_parser_ignores_empty_or_non_dm_tokens(self) -> None:
        self.assertEqual(
            parse_issue_dm_variables("USUBJID, DM:, DM:RFICDTC"),
            parse_dm_variables(("DM:RFICDTC",)),
        )


if __name__ == "__main__":
    unittest.main()
