from __future__ import annotations

import unittest

from app.services import chapter_knowledge_pack_service
from app.services import generation_knowledge_projection_service


class LocationFlowKnowledgeProjectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.chapter = {
            "selected_canon_refs": [
                {"record_id": "luca", "record_type": "character", "label": "Luca"},
                {"record_id": "pollino", "record_type": "location", "label": "Pollino"},
                {"record_id": "rome", "record_type": "location", "label": "Rome"},
            ],
            "pov": [],
            "pov_type": "",
            "pov_omniscient_style": "",
            "assigned_event_refs": [],
            "event_placements": [],
            "location_flow": {
                "mode": "ordered_travel",
                "author_confirmed": True,
                "paths": [
                    {
                        "path_id": "main",
                        "traveler_refs": ["luca"],
                        "stages": [
                            {"location_ref": "pollino", "role": "depart_from", "ordinal": 1},
                            {
                                "chapter_local_label": "Small village",
                                "parent_location_ref": "pollino",
                                "role": "end_here",
                                "ordinal": 2,
                            },
                        ],
                        "destination": {"location_ref": "rome", "status": "not_reached"},
                    }
                ],
            },
        }

    def test_execution_contract_excludes_not_reached_destination_from_required_locations(self) -> None:
        contract = chapter_knowledge_pack_service._build_chapter_execution_contract(
            self.chapter
        )

        self.assertEqual(
            [item["record_id"] for item in contract["required_location_refs"]],
            ["pollino"],
        )
        self.assertEqual(
            [item["record_id"] for item in contract["destination_location_refs"]],
            ["rome"],
        )
        self.assertEqual(
            contract["location_scope_policy"]["mode"],
            "multiple_parent_explicit_transitions",
        )
        self.assertEqual(
            contract["location_scope_policy"]["paths"][0]["stages"][1]["chapter_local_label"],
            "Small village",
        )
        self.assertEqual(
            contract["location_scope_policy"]["destination_locations"][0]["status"],
            "not_reached",
        )
        self.assertEqual(
            contract["location_scope_policy"]["paths"][0]["traveler_presentations"],
            ["Luca"],
        )

    def test_provider_projection_keeps_role_aware_location_authority(self) -> None:
        contract = chapter_knowledge_pack_service._build_chapter_execution_contract(
            self.chapter
        )
        projection = generation_knowledge_projection_service.build_projection(
            {
                "project_id": "test-project",
                "book_number": 1,
                "chapter_number": 5,
                "selected_canon_refs": self.chapter["selected_canon_refs"],
                "chapter_execution_contract": contract,
                "typed_authorized_facts": {
                    "schema_version": "typed_authorized_facts_v1",
                    "claims": [
                        {
                            "claim_id": "luca_present",
                            "subject": {
                                "kind": "record_ref",
                                "record_id": "luca",
                                "record_type": "character",
                                "role": "participant",
                                "entity_type": "character",
                            },
                            "predicate": "appears_in_chapter",
                            "object": {
                                "kind": "literal",
                                "value_type": "boolean",
                                "value": True,
                            },
                            "scope": {"book_number": 1, "chapter_number": 5},
                            "required": True,
                        }
                    ],
                    "forbidden_reveal_categories": [],
                },
            },
            raw_chapter_text="",
            generation_guardrails={"authority": "test"},
        )

        execution = projection["projection"]["chapter_execution"]
        self.assertEqual(
            execution["location_scope_policy"]["mode"],
            "multiple_parent_explicit_transitions",
        )
        self.assertEqual(
            [item["record_id"] for item in execution["required_locations"]],
            ["pollino"],
        )
        self.assertEqual(
            [item["record_id"] for item in execution["destination_locations"]],
            ["rome"],
        )

    def test_required_location_rule_keeps_nonarrival_boundary(self) -> None:
        contract = chapter_knowledge_pack_service._build_chapter_execution_contract(
            self.chapter
        )
        rules = chapter_knowledge_pack_service.build_candidate_validation_rules(
            {"chapter_execution_contract": contract}
        )
        rule = next(item for item in rules if item["rule_type"] == "REQUIRED_LOCATIONS")

        self.assertIn("ordered movement", rule["instruction"])
        policy = rule["parameters"]["location_scope_policy"]
        self.assertEqual(policy["destination_locations"][0]["label"], "Rome")
        self.assertEqual(policy["reference_only_locations"], [])
        self.assertTrue(policy["transition_evidence_required"])


if __name__ == "__main__":
    unittest.main()
