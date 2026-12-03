from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from cdisc_rules_checker.rule_catalog import RuleCatalog


class RuleCatalogTests(unittest.TestCase):
    def test_lookup_requires_version_and_revision_and_preserves_references(
        self,
    ) -> None:
        catalog = RuleCatalog.from_rules(
            [
                {
                    "core_id": "CORE-1",
                    "description": "Example",
                    "authorities": [
                        {
                            "Standards": [
                                {
                                    "References": [
                                        {"Document": "SDTMIG", "Section": "DM"},
                                        {"Document": "SDTMIG", "Section": "CO"},
                                    ]
                                }
                            ]
                        }
                    ],
                }
            ],
            standard="SDTMIG",
            standard_version="3.4",
            rules_revision="r1",
            rules_sha256="a" * 64,
        )

        self.assertEqual(len(catalog.entries), 2)
        self.assertEqual(
            len(
                catalog.lookup(
                    "CORE-1",
                    standard_version="3.4",
                    rules_revision="r1",
                    rules_sha256="a" * 64,
                )
            ),
            2,
        )
        self.assertEqual(
            catalog.lookup(
                "CORE-1",
                standard_version="3.3",
                rules_revision="r1",
                rules_sha256="a" * 64,
            ),
            (),
        )
        self.assertEqual(
            catalog.lookup(
                "CORE-1",
                standard_version="3.4",
                rules_revision="r1",
                rules_sha256="b" * 64,
            ),
            (),
        )

    def test_load_keeps_unmapped_rules_visible(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "catalog.json"
            path.write_text(
                json.dumps(
                    {
                        "entries": [
                            {
                                "core_id": "CORE-2",
                                "standard": "SDTMIG",
                                "standard_version": "3.4",
                                "rules_revision": "r1",
                                "mapping_status": "NOT MAPPED",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            catalog = RuleCatalog.load(path)
        self.assertEqual(catalog.entries[0].mapping_status, "NOT MAPPED")

    def test_from_rules_filters_standard_version_and_expands_citations(self) -> None:
        catalog = RuleCatalog.from_rules(
            [
                {
                    "core_id": "CORE-3",
                    "authorities": [
                        {
                            "Standards": [
                                {
                                    "Name": "SDTMIG",
                                    "Version": "3.4",
                                    "References": [
                                        {
                                            "Citations": [
                                                {
                                                    "Document": "IG v3.4",
                                                    "Section": "6.3",
                                                    "Item": "Assumption 1",
                                                },
                                                {
                                                    "Document": "IG v3.4",
                                                    "Section": "6.4",
                                                    "Item": "Assumption 2",
                                                },
                                            ],
                                            "Rule_Identifier": {"Id": "CG0003"},
                                        }
                                    ],
                                },
                                {
                                    "Name": "SDTMIG",
                                    "Version": "3.2",
                                    "References": [
                                        {
                                            "Citations": [
                                                {
                                                    "Document": "IG v3.2",
                                                    "Section": "6.1",
                                                }
                                            ]
                                        }
                                    ],
                                },
                            ]
                        }
                    ],
                }
            ],
            standard="SDTMIG",
            standard_version="3.4",
            rules_revision="r1",
            rules_sha256="a" * 64,
        )

        self.assertEqual(len(catalog.entries), 2)
        self.assertEqual(
            {(entry.section, entry.item) for entry in catalog.entries},
            {("6.3", "Assumption 1"), ("6.4", "Assumption 2")},
        )
        self.assertTrue(
            all(entry.mapping_status == "MAPPED" for entry in catalog.entries)
        )
