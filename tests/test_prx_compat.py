from __future__ import annotations

import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from clinical_data_viewer.codegen.sas.filter_renderer import sas_filter_expression
from clinical_data_viewer.data_store import DataStore
from clinical_data_viewer.domain import SortSpec, VariableMetadata
from clinical_data_viewer.filter_ast import serialize_filter_ast
from clinical_data_viewer.filter_engine import FilterEngine, WhereValidationError
from clinical_data_viewer.prx_compat import (
    PrxMatchCancelledError,
    PrxMatchTimeoutError,
    RegexQueryContext,
    parse_prx_literal,
    parse_viewer_pattern,
    prxmatch_position,
    register_sqlite_prxmatch,
)
from clinical_data_viewer.where_parser import WhereSyntaxError, parse_where

VARIABLES = (VariableMetadata("AETERM", kind="character", length=200),)


class PrxCompatibilityTests(unittest.TestCase):
    def test_re_and_prxmatch_have_one_canonical_tree(self) -> None:
        self.assertEqual(
            parse_where("AETERM RE 'pain'"),
            parse_where("PRXMATCH('/pain/', AETERM) > 0"),
        )
        self.assertEqual(
            parse_where("AETERM NOT RE '(?i)pain'"),
            parse_where("PRXMATCH('/pain/i', AETERM) = 0"),
        )

    def test_backslashes_and_delimiters_survive_parser(self) -> None:
        expression = parse_where(r"PRXMATCH('/a\d+\/b/i', AETERM) > 0")
        pattern = expression.left.arguments[0].value
        self.assertEqual(pattern.body, r"a\d+\/b")
        self.assertEqual(pattern.modifiers, ("i",))

    def test_profile_rejects_unknown_or_duplicate_modifiers(self) -> None:
        with self.assertRaises(WhereSyntaxError):
            parse_where("PRXMATCH('/pain/x', AETERM) > 0")
        with self.assertRaises(WhereSyntaxError):
            parse_where("PRXMATCH('/pain/ii', AETERM) > 0")
        with self.assertRaises(WhereSyntaxError):
            parse_where("AETERM RE '(?x)pain'")

    def test_position_is_sas_style_and_missing_is_zero(self) -> None:
        pattern = parse_prx_literal(r"/pain/i")
        self.assertEqual(prxmatch_position(pattern, "A PAIN"), 3)
        self.assertEqual(prxmatch_position(pattern, "other"), 0)
        self.assertEqual(prxmatch_position(pattern, None), 0)

    def test_sqlite_udf_executes_bound_pattern(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            register_sqlite_prxmatch(connection)
            row = connection.execute(
                "SELECT sas_prxmatch(?, ?), sas_prxmatch(?, ?)",
                ("/pain/i", "A PAIN", "/pain/", "other"),
            ).fetchone()
            self.assertEqual(row, (3, 0))
        finally:
            connection.close()

    def test_filter_engine_and_sas_renderer_use_same_pattern(self) -> None:
        text = r"AETERM RE '(?i)^pain\d+$'"
        compiled = FilterEngine(VARIABLES).compile(text)
        self.assertEqual(compiled.parameters, (r"/^pain\d+$/i", 0))
        ast = serialize_filter_ast(text, VARIABLES)
        self.assertEqual(
            sas_filter_expression(ast), r"PRXMATCH('/^pain\d+$/i', AETERM) > 0"
        )

    def test_unverified_position_comparisons_are_rejected(self) -> None:
        with self.assertRaises(WhereValidationError):
            FilterEngine(VARIABLES).compile("PRXMATCH('/pain/', AETERM) = 3")
        with self.assertRaises(WhereValidationError):
            FilterEngine(VARIABLES).compile("PRXMATCH('/pain/', AETERM) >= 1")

        self.assertEqual(
            FilterEngine(VARIABLES)
            .compile("PRXMATCH('/pain/', AETERM) = 0")
            .parameters,
            ("/pain/", 0),
        )
        self.assertEqual(
            FilterEngine(VARIABLES)
            .compile("PRXMATCH('/pain/', AETERM) != 0")
            .parameters,
            ("/pain/", 0),
        )

    def test_statement_wrapper_round_trips_without_reparsing_pattern_text(self) -> None:
        expression = parse_where(r"where AETERM RE '(?i)pain;?' ;")
        compiled = FilterEngine(VARIABLES).compile_expression(expression)
        self.assertEqual(compiled.parameters, ("/pain;?/i", 0))
        with self.assertRaises(WhereSyntaxError):
            parse_where("where AETERM = 'pain'; AETERM = 'headache';")

    def test_where_named_variable_is_not_treated_as_statement_wrapper(self) -> None:
        variables = (VariableMetadata("WHERE", kind="character", length=8),)
        expression = parse_where('WHERE = "Y"')
        self.assertEqual(
            FilterEngine(variables).compile_expression(expression).parameters, ("Y",)
        )

    def test_timeout_is_typed(self) -> None:
        pattern = parse_viewer_pattern(r"(a+)+$")
        with self.assertRaises(PrxMatchTimeoutError):
            prxmatch_position(pattern, "a" * 100_000 + "!", timeout=0.0001)

    def test_query_context_checks_deadline_after_match(self) -> None:
        pattern = parse_prx_literal(r"/pain/")
        context = RegexQueryContext.with_timeout(1.0)

        class Match:
            def start(self):
                return 0

        class Compiled:
            def search(self, _value, *, timeout):
                self.assert_timeout = timeout
                context.deadline_monotonic = time.monotonic() - 1
                return Match()

        with (
            patch(
                "clinical_data_viewer.prx_compat._compile_pattern",
                return_value=Compiled(),
            ),
            self.assertRaises(PrxMatchTimeoutError),
        ):
            prxmatch_position(pattern, "pain", context=context)

    def test_query_context_cancellation_is_typed(self) -> None:
        context = RegexQueryContext(cancellation=lambda: True)
        with self.assertRaises(PrxMatchCancelledError):
            prxmatch_position(parse_prx_literal(r"/pain/"), "pain", context=context)

    def test_query_context_deadline_interrupts_sqlite(self) -> None:
        import time

        context = RegexQueryContext(deadline_monotonic=time.monotonic() - 1)
        connection = sqlite3.connect(":memory:")
        try:
            register_sqlite_prxmatch(connection, context=context)
            with self.assertRaises(sqlite3.OperationalError):
                connection.execute(
                    "SELECT sas_prxmatch(?, ?)", ("/pain/", "pain")
                ).fetchone()
            with self.assertRaises(PrxMatchTimeoutError):
                context.raise_if_failed()
        finally:
            connection.close()

    def test_datastore_maps_query_deadline_instead_of_returning_zero_rows(self) -> None:
        import time

        from clinical_data_viewer.domain import DatasetMetadata

        metadata = (VariableMetadata("AETERM", kind="character", length=20),)
        dataset_metadata = DatasetMetadata("AE", variables=metadata, row_count=1)
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "dataset.sqlite"
            connection = sqlite3.connect(database)
            try:
                connection.execute(
                    'CREATE TABLE dataset (_source_row INTEGER PRIMARY KEY, "AETERM" TEXT)'
                )
                connection.execute("INSERT INTO dataset VALUES (1, 'pain')")
                connection.commit()
            finally:
                connection.close()
            context = RegexQueryContext(deadline_monotonic=time.monotonic() - 1)
            with self.assertRaises(PrxMatchTimeoutError):
                DataStore().query_page(
                    database,
                    dataset_metadata,
                    ["AETERM"],
                    FilterEngine(metadata).compile("AETERM RE 'pain'"),
                    SortSpec("AETERM"),
                    0,
                    20,
                    regex_context=context,
                )

    def test_datastore_non_page_queries_map_query_deadline(self) -> None:
        import time

        from clinical_data_viewer.domain import DatasetMetadata

        metadata = (VariableMetadata("AETERM", kind="character", length=20),)
        dataset_metadata = DatasetMetadata("AE", variables=metadata, row_count=1)
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "dataset.sqlite"
            connection = sqlite3.connect(database)
            try:
                connection.execute(
                    'CREATE TABLE dataset (_source_row INTEGER PRIMARY KEY, "AETERM" TEXT)'
                )
                connection.execute("INSERT INTO dataset VALUES (1, 'pain')")
                connection.commit()
            finally:
                connection.close()
            compiled = FilterEngine(metadata).compile("AETERM RE 'pain'")
            for operation in (
                lambda context: DataStore().find_text(
                    database,
                    dataset_metadata,
                    ["AETERM"],
                    compiled,
                    SortSpec("AETERM"),
                    "pain",
                    0,
                    regex_context=context,
                ),
                lambda context: DataStore().distinct_values(
                    database,
                    dataset_metadata,
                    "AETERM",
                    compiled,
                    regex_context=context,
                ),
            ):
                context = RegexQueryContext(deadline_monotonic=time.monotonic() - 1)
                with self.assertRaises(PrxMatchTimeoutError):
                    operation(context)

    def test_datastore_applies_display_encoding_overlay_inside_prxmatch(self) -> None:
        metadata = (VariableMetadata("AETERM", kind="character", length=200),)
        from clinical_data_viewer.domain import DatasetMetadata

        dataset_metadata = DatasetMetadata(
            name="AE",
            variables=metadata,
            row_count=1,
        )
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "dataset.sqlite"
            connection = sqlite3.connect(database)
            try:
                connection.execute(
                    'CREATE TABLE dataset (_source_row INTEGER PRIMARY KEY, "AETERM" TEXT)'
                )
                connection.execute("INSERT INTO dataset VALUES (1, 'corrupt')")
                connection.execute(
                    "CREATE TABLE display_encoding_overrides "
                    "(_source_row INTEGER, variable TEXT, value TEXT, encoding TEXT)"
                )
                connection.execute(
                    "INSERT INTO display_encoding_overrides VALUES (1, 'AETERM', 'PAIN', 'UTF-8')"
                )
                connection.commit()
            finally:
                connection.close()
            compiled = FilterEngine(metadata).compile("AETERM RE '(?i)pain'")
            page = DataStore().query_page(
                database,
                dataset_metadata,
                ["AETERM"],
                compiled,
                SortSpec("AETERM", True),
                0,
                20,
                display_encodings={"AETERM": "UTF-8"},
            )
            self.assertEqual(page.source_rows, (1,))
            self.assertEqual(page.rows, (("PAIN",),))


if __name__ == "__main__":
    unittest.main()
