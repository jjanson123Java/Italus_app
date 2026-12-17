from __future__ import annotations

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = (ROOT / "frontend" / "workspace.js").read_text(encoding="utf-8")


class ChapterPlannerVNextUiTests(unittest.TestCase):
    def test_direction_workflow_is_visible_and_author_confirmed(self) -> None:
        for expected in (
            'id="chapter-development-section"',
            'id="chapter-development-type"',
            'id="chapter-direction-starting-state"',
            'id="chapter-direction-progression"',
            'id="chapter-direction-ending"',
            'id="chapter-direction-confirmed"',
            "Introduce — begin a development",
            "Continue — carry an active development forward",
            "Escalate — increase conflict, danger, certainty, or cost",
            "Apex — deliver the decisive turn",
            "Resolve — complete the active development",
            "Aftermath — dramatize consequences",
            "Transition — move time, place, or viewpoint focus",
        ):
            self.assertIn(expected, WORKSPACE)

    def test_beats_are_optional_disabled_by_default_and_preserve_existing_controls(self) -> None:
        self.assertIn('id="chapter-optional-beats-section"', WORKSPACE)
        self.assertIn('id="chapter-beats-enabled"', WORKSPACE)
        self.assertIn("Detailed beats are optional and remain off until you enable them", WORKSPACE)
        master_handler = WORKSPACE.split(
            "document.getElementById('chapter-beats-enabled')?.addEventListener", 1
        )[1].split("document.getElementById('chapter-plan-amend-load')", 1)[0]
        self.assertNotIn("node.checked = enabled", master_handler)
        self.assertIn("existing beat drafts remain saved", master_handler)
        self.assertIn("const beatMasterDisabled = chapterBeats.length === 0", WORKSPACE)
        self.assertIn("No optional beats added", WORKSPACE)
        self.assertIn("Add a beat before enabling beat guidance", WORKSPACE)
        self.assertIn("optionalBeats.length > 0", WORKSPACE)
        for existing in (
            'id="chapter-selected-section"',
            'id="chapter-event-sequence-section"',
            'id="chapter-generation-kickoff-section"',
            'id="chapter-story-controls-section"',
            'id="chapter-pov-settings-section"',
        ):
            self.assertIn(existing, WORKSPACE)

    def test_save_payload_includes_direction_and_beats(self) -> None:
        self.assertIn("chapter_development: draft.chapter_development", WORKSPACE)
        self.assertIn("chapter_direction: draft.chapter_direction", WORKSPACE)
        self.assertIn("optional_beats: draft.optional_beats", WORKSPACE)
        self.assertIn("include_approved_beats: draft.include_approved_beats", WORKSPACE)
        self.assertIn("Chapter Direction and optional beats", WORKSPACE)

    def test_stale_conflict_and_reopen_copy_are_author_facing(self) -> None:
        self.assertIn("This direction changed after the chapter was prepared", WORKSPACE)
        self.assertIn("This beat conflicts with current chapter authority", WORKSPACE)
        self.assertIn("Reopened chapter", WORKSPACE)

    def test_beat_interactions_preserve_author_control_and_dependency_order(self) -> None:
        self.assertIn("approved: false", WORKSPACE)
        self.assertIn("enabled: false", WORKSPACE)
        self.assertIn("required_in_prose: false", WORKSPACE)
        self.assertIn("targetBeat.pinned === true", WORKSPACE)
        self.assertIn("dependencyOrderIsValid", WORKSPACE)
        self.assertIn("depends on another beat that must remain earlier", WORKSPACE)

    def test_unsaved_and_reopened_workflows_retain_direction_fields(self) -> None:
        self.assertIn("chapter_development: draft.chapter_development", WORKSPACE)
        self.assertIn("chapter_direction: draft.chapter_direction", WORKSPACE)
        self.assertIn("optional_beats: draft.optional_beats", WORKSPACE)
        self.assertIn("captureChapterPlannerDraft();", WORKSPACE)
        self.assertIn("Reopened chapter:", WORKSPACE)


if __name__ == "__main__":
    unittest.main()
