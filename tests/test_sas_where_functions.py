from __future__ import annotations

import sqlite3
import unittest

from clinical_data_viewer.codegen.sas.filter_renderer import sas_filter_expression
from clinical_data_viewer.domain import VariableMetadata
from clinical_data_viewer.filter_ast import serialize_filter_ast
from clinical_data_viewer.filter_engine import FilterEngine, WhereValidationError
from clinical_data_viewer.sas_where_functions import (
    register_sas_where_functions,
    sas_countw,
    sas_scan,
)
from clinical_data_viewer.sqlite_access import connect_attachment_workspace
from clinical_data_viewer.where_parser import parse_where

VARIABLES = (
    VariableMetadata("VALUE", kind="character"),
    VariableMetadata("TEXT", kind="character"),
    VariableMetadata("USUBJID", kind="character"),
    VariableMetadata("PARAMCD", kind="character"),
)

FIXED_WIDTH_VARIABLES = (
    VariableMetadata("TEXT", kind="character", length=8),
    VariableMetadata("VALUE", kind="character", length=8),
)


class SasWhereFunctionTests(unittest.TestCase):
    def test_omitted_arguments_are_distinct_ast_nodes_and_render_slots(self) -> None:
        text = "COMPRESS(VALUE,,'kd') = '123'"
        expression = parse_where(text)
        ast = serialize_filter_ast(text, VARIABLES)

        self.assertEqual(
            ast["left"]["arguments"][1],  # type: ignore[index]
            {"type": "omitted_argument"},
        )
        self.assertEqual(
            sas_filter_expression(ast),
            "COMPRESS(VALUE, , 'kd') = '123'",
        )
        self.assertEqual(
            expression.left.arguments[1].__class__.__name__, "OmittedArgumentOperand"
        )

    def test_function_registry_compiles_nested_and_predicate_forms(self) -> None:
        engine = FilterEngine(VARIABLES)
        cases = {
            "STRIP(TEXT) = 'A'": "sas_strip",
            "COMPRESS(VALUE,,'kd') = '123'": "sas_compress",
            "SCAN(USUBJID,-1,'-') = '001'": "sas_scan",
            "COUNTW(USUBJID,'-') BETWEEN 2 AND 4": "sas_countw",
            "SUBSTR(UPCASE(PARAMCD),1,2) = 'AV'": "sas_substr",
        }
        for text, function_name in cases.items():
            with self.subTest(text=text):
                self.assertIn(function_name, engine.compile(text).sql)

    def test_sas_renderer_preserves_new_function_signatures(self) -> None:
        cases = {
            "STRIP(TEXT) = 'A'": "STRIP(TEXT) = 'A'",
            "SUBSTR(PARAMCD,1,2) = 'AV'": "SUBSTR(PARAMCD, 1, 2) = 'AV'",
            "SCAN(USUBJID,-1,'-') = '001'": "SCAN(USUBJID, -1, '-') = '001'",
            "COUNTW(TEXT,'-') = 3": "COUNTW(TEXT, '-') = 3",
            "COMPRESS(VALUE,,'kd') = '12'": "COMPRESS(VALUE, , 'kd') = '12'",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                ast = serialize_filter_ast(text, VARIABLES)
                self.assertEqual(sas_filter_expression(ast), expected)

    def test_unknown_and_invalid_function_arguments_are_rejected(self) -> None:
        engine = FilterEngine(VARIABLES)
        with self.assertRaisesRegex(WhereValidationError, "Unsupported WHERE function"):
            engine.compile("TRANWRD(TEXT, 'A', 'B') = 'C'")
        with self.assertRaisesRegex(WhereValidationError, "exactly one argument"):
            engine.compile("STRIP(TEXT, 'x') = 'A'")
        with self.assertRaisesRegex(
            WhereValidationError, "Unsupported COMPRESS modifier"
        ):
            engine.compile("COMPRESS(VALUE,,'x') = '123'")
        with self.assertRaisesRegex(
            WhereValidationError, "Duplicate COMPRESS modifier"
        ):
            engine.compile("COMPRESS(VALUE,,'dd') = '123'")
        with self.assertRaisesRegex(
            WhereValidationError, "Unsupported COUNTW modifier"
        ):
            engine.compile("COUNTW(TEXT, '-', 'x') = 1")

    def test_registered_runtime_matches_independent_expected_values(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            register_sas_where_functions(connection)
            row = connection.execute(
                "SELECT sas_strip(?), sas_substr(?, ?, ?), "
                "sas_compress(?, NULL, ?), sas_scan(?, ?, ?, ?), "
                "sas_countw(?, ?, NULL)",
                (
                    "  PAIN  ",
                    "ABCDE",
                    2,
                    3,
                    "a1 2b",
                    "kd",
                    "101-001",
                    -1,
                    "-",
                    None,
                    "A-B-C",
                    "-",
                ),
            ).fetchone()
        finally:
            connection.close()
        self.assertEqual(row, ("PAIN", "BCD", "12", "001", 3))

    def test_omitted_and_explicit_empty_arguments_keep_distinct_semantics(self) -> None:
        engine = FilterEngine(VARIABLES)
        omitted = engine.compile("COMPRESS(VALUE) = 'a1 2b'")
        explicit_empty = engine.compile("COMPRESS(VALUE, '') = 'a1 2b'")
        connection = sqlite3.connect(":memory:")
        try:
            register_sas_where_functions(connection)
            connection.execute("CREATE TABLE dataset (VALUE TEXT)")
            connection.execute("INSERT INTO dataset VALUES (?)", ("a1 2b",))
            row = connection.execute(
                "SELECT sas_compress(?, NULL, NULL), sas_compress(?, '', NULL)",
                ("a1 2b", "a1 2b"),
            ).fetchone()
            self.assertEqual(row, ("a12b", "a1 2b"))
            self.assertEqual(
                connection.execute(
                    f"SELECT {omitted.sql} FROM dataset", omitted.parameters
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                connection.execute(
                    f"SELECT {explicit_empty.sql} FROM dataset",
                    explicit_empty.parameters,
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()

    def test_word_scanner_keeps_scan_and_countw_consistent(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            register_sas_where_functions(connection)
            row = connection.execute(
                "SELECT sas_scan(?, ?, ?, NULL), sas_scan(?, ?, ?, NULL), "
                "sas_countw(?, ?, NULL), sas_countw(?, ?, 'm')",
                (
                    "A--C",
                    2,
                    "-",
                    "A-B-C",
                    -1,
                    "-",
                    "A-B-C",
                    "-",
                    "A--C",
                    "-",
                ),
            ).fetchone()
        finally:
            connection.close()
        self.assertEqual(row, ("C", "C", 3, 3))

    def test_word_scanner_matches_sas_fixed_width_and_omitted_charlist_rules(
        self,
    ) -> None:
        padded = "-A-B-".ljust(8)
        self.assertEqual(sas_countw(padded, "-"), 3)
        self.assertEqual(sas_countw("".ljust(8), "-"), 1)
        self.assertEqual(sas_scan(padded, -1, "-"), "   ")
        self.assertEqual(sas_scan("A-B-C".ljust(8), 1, None, "q"), "A-B-C   ")
        self.assertEqual(sas_scan('A-"B-C"-D'.ljust(8), 1, None, "q"), 'A-"B-C"-D')

    def test_filter_engine_restores_fixed_width_before_character_functions(
        self,
    ) -> None:
        engine = FilterEngine(FIXED_WIDTH_VARIABLES)
        compiled = engine.compile("COUNTW(TEXT, '-') = 3")
        self.assertIn("sas_fixed_character", compiled.sql)
        connection = sqlite3.connect(":memory:")
        try:
            register_sas_where_functions(connection)
            connection.execute('CREATE TABLE dataset ("TEXT" TEXT)')
            connection.execute("INSERT INTO dataset VALUES (?)", ("-A-B-",))
            self.assertEqual(
                connection.execute(
                    f"SELECT {compiled.sql} FROM dataset", compiled.parameters
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()

    def test_substr_rejects_unverified_nonpositive_positions(self) -> None:
        with self.assertRaisesRegex(WhereValidationError, "positive integer"):
            FilterEngine(VARIABLES).compile("SUBSTR(TEXT, 0, 1) = 'A'")

    def test_public_connection_path_registers_character_functions(self) -> None:
        connection = connect_attachment_workspace()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT sas_countw(?, ?, NULL)", ("A-B-C", "-")
                ).fetchone()[0],
                3,
            )
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
