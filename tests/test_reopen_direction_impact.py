from __future__ import annotations

import unittest

from app.services import chapter_continuity_impact_service as service


def commit(*, content: str, established: list[str] | None = None, commit_id: str = "ac_1") -> dict:
    return {
        "commit_id": commit_id,
        "accepted_content_sha256": content,
        "established": [
            {"target_ref": ref, "establishment_type": "event_established"}
            for ref in (established or [])
        ],
    }


def plan(*, continuity_hash: str = "old", refs: list[str] | None = None, accepted: bool = False) -> dict:
    return {
        "book_number": 1,
        "chapter_number": 2,
        "status": "complete",
        "accepted_continuity": accepted,
        "chapter_direction": {
            "author_confirmed": True,
            "source_continuity_sha256": continuity_hash,
            "starting_state": {
                "summary": "Continue from the prior chapter.",
                "source_refs": refs or [],
            },
        },
        "optional_beats": [
            {
                "beat_id": "beat_1",
                "approved": True,
                "instruction": "Carry the consequence forward.",
                "source_continuity_sha256": continuity_hash,
                "source_refs": refs or [],
            }
        ],
    }


class ReopenDirectionImpactTests(unittest.TestCase):
    def test_text_only_recommit_with_same_authority_is_compatible(self) -> None:
        result = service.assess_downstream_impact(
            prior_commit=commit(content="same", established=["evt_1"]),
            new_commit=commit(content="same", established=["evt_1"], commit_id="ac_2"),
            downstream_plan=plan(refs=["evt_1"]),
            downstream_draft=None,
        )
        self.assertEqual("COMPATIBLE", result["status"])
        self.assertTrue(result["automatic_refresh_allowed"])
        self.assertIsNone(result["card"])

    def test_changed_prose_without_structured_conflict_requires_review(self) -> None:
        result = service.assess_downstream_impact(
            prior_commit=commit(content="before", established=["evt_1"]),
            new_commit=commit(content="after", established=["evt_1"], commit_id="ac_2"),
            downstream_plan=plan(refs=["evt_1"]),
            downstream_draft={"generation_id": "gen_2", "accepted": False},
        )
        self.assertEqual("REVIEW", result["status"])
        self.assertFalse(result["automatic_refresh_allowed"])
        self.assertTrue(result["preserve_downstream_draft"])
        self.assertEqual("upstream_continuity_impact", result["card"]["card_type"])

    def test_text_only_scope_can_refresh_but_planner_scope_requires_review(self) -> None:
        text_only = service.assess_downstream_impact(
            prior_commit={
                **commit(content="before", established=["evt_1"]),
                "supersession_mode": "text_correction",
            },
            new_commit=commit(content="after", established=["evt_1"], commit_id="ac_2"),
            downstream_plan=plan(refs=["evt_1"]),
            downstream_draft=None,
        )
        planner_change = service.assess_downstream_impact(
            prior_commit={
                **commit(content="before", established=["evt_1"]),
                "supersession_mode": "planner_and_text_correction",
            },
            new_commit=commit(content="after", established=["evt_1"], commit_id="ac_2"),
            downstream_plan=plan(refs=["evt_1"]),
            downstream_draft=None,
        )
        self.assertEqual("COMPATIBLE", text_only["status"])
        self.assertEqual("REVIEW", planner_change["status"])

    def test_text_only_recommit_preserves_existing_unaccepted_draft_for_review(self) -> None:
        result = service.assess_downstream_impact(
            prior_commit={
                **commit(content="before"),
                "supersession_mode": "text_correction",
            },
            new_commit=commit(content="after", commit_id="ac_2"),
            downstream_plan=plan(),
            downstream_draft={"generation_id": "gen_existing", "accepted": False},
        )
        self.assertEqual("REVIEW", result["status"])
        self.assertTrue(result["preserve_downstream_draft"])

    def test_removed_established_ref_is_a_contradiction(self) -> None:
        result = service.assess_downstream_impact(
            prior_commit=commit(content="before", established=["evt_1"]),
            new_commit=commit(content="after", established=[], commit_id="ac_2"),
            downstream_plan=plan(refs=["evt_1"]),
            downstream_draft=None,
        )
        self.assertEqual("CONTRADICTION", result["status"])
        self.assertEqual(["evt_1"], result["removed_authority_refs"])
        self.assertFalse(result["automatic_refresh_allowed"])

    def test_unrelated_establishment_change_is_review_not_false_conflict(self) -> None:
        result = service.assess_downstream_impact(
            prior_commit=commit(content="before", established=["evt_1"]),
            new_commit=commit(content="after", established=["evt_2"], commit_id="ac_2"),
            downstream_plan=plan(refs=["evt_other"]),
            downstream_draft=None,
        )
        self.assertEqual("REVIEW", result["status"])
        self.assertEqual([], result["affected_authority_refs"])

    def test_dependency_that_matches_neither_commit_is_stale(self) -> None:
        result = service.assess_downstream_impact(
            prior_commit={**commit(content="before"), "document_content_hash": "old"},
            new_commit={**commit(content="after", commit_id="ac_2"), "document_content_hash": "new"},
            downstream_plan=plan(continuity_hash="unrelated"),
            downstream_draft=None,
        )
        self.assertEqual("STALE", result["status"])
        self.assertFalse(result["automatic_refresh_allowed"])

    def test_location_flow_continuity_dependency_is_not_ignored(self) -> None:
        downstream = plan(continuity_hash="")
        downstream["location_flow"] = {
            "mode": "ordered_travel",
            "source_continuity_sha256": "unrelated",
        }
        result = service.assess_downstream_impact(
            prior_commit={**commit(content="before"), "document_content_hash": "old"},
            new_commit={**commit(content="after", commit_id="ac_2"), "document_content_hash": "new"},
            downstream_plan=downstream,
            downstream_draft=None,
        )
        self.assertEqual("STALE", result["status"])

    def test_accepted_downstream_chapter_is_never_silently_rewritten(self) -> None:
        result = service.assess_downstream_impact(
            prior_commit=commit(content="before"),
            new_commit=commit(content="after", commit_id="ac_2"),
            downstream_plan=plan(accepted=True),
            downstream_draft={"accepted": True},
        )
        self.assertEqual("REVIEW", result["status"])
        self.assertFalse(result["automatic_refresh_allowed"])
        self.assertTrue(result["preserve_downstream_draft"])
        self.assertIn("accepted", result["author_message"].lower())

    def test_card_is_author_facing_and_contains_no_internal_ids(self) -> None:
        result = service.assess_downstream_impact(
            prior_commit=commit(content="before", established=["evt_internal"]),
            new_commit=commit(content="after", established=[], commit_id="ac_2"),
            downstream_plan=plan(refs=["evt_internal"]),
            downstream_draft=None,
        )
        serialized = str(result["card"])
        self.assertNotIn("evt_internal", serialized)
        self.assertNotIn("ac_", serialized)

    def test_unreadable_draft_inventory_fails_closed(self) -> None:
        result = service.assess_downstream_impact(
            prior_commit={
                **commit(content="same"),
                "supersession_mode": "text_correction",
            },
            new_commit=commit(content="same", commit_id="ac_2"),
            downstream_plan=plan(),
            downstream_draft={"lookup_unavailable": True},
        )
        self.assertEqual("REVIEW", result["status"])
        self.assertFalse(result["automatic_refresh_allowed"])


if __name__ == "__main__":
    unittest.main()
