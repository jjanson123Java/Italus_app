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

    def test_using_a_beat_is_one_author_choice_with_one_internal_contract(self) -> None:
        self.assertIn("data-chapter-beat-use", WORKSPACE)
        self.assertIn("Use this beat", WORKSPACE)
        self.assertIn("approved: useBeat", WORKSPACE)
        self.assertIn("enabled: useBeat", WORKSPACE)
        self.assertIn("required_in_prose: useBeat", WORKSPACE)
        self.assertNotIn("data-chapter-beat-approved", WORKSPACE)
        self.assertNotIn("data-chapter-beat-enabled", WORKSPACE)
        self.assertNotIn("data-chapter-beat-required", WORKSPACE)
        self.assertNotIn("I approve this beat", WORKSPACE)
        self.assertNotIn("Require it in prose", WORKSPACE)

    def test_author_can_suggest_and_remove_optional_beats(self) -> None:
        self.assertIn('id="chapter-beat-suggest"', WORKSPACE)
        self.assertIn('data-chapter-beat-remove', WORKSPACE)
        self.assertIn("function suggestChapterBeats()", WORKSPACE)
        self.assertIn("function removeChapterBeat(beatId)", WORKSPACE)
        self.assertIn("draft.include_approved_beats = false", WORKSPACE)
        self.assertIn("Suggestion removed from this unsaved Chapter Plan", WORKSPACE)
        self.assertIn("suggestions to this unsaved Chapter Plan", WORKSPACE)
        self.assertIn('id="chapter-direction-status"', WORKSPACE)
        self.assertIn(
            "Direction confirmed in this draft. Save Chapter Plan, then open Optional Chapter Beats",
            WORKSPACE,
        )
        self.assertIn("updateChapterDirectionNextStep", WORKSPACE)

    def test_order_controls_are_not_offered_when_authority_forbids_the_move(self) -> None:
        self.assertIn("function chapterBeatCanMove", WORKSPACE)
        self.assertIn("const canMoveEarlier = chapterBeatCanMove", WORKSPACE)
        self.assertIn("const canMoveLater = chapterBeatCanMove", WORKSPACE)
        self.assertIn("Beat ${index + 1} of ${chapterBeats.length}", WORKSPACE)
        self.assertIn("canMoveEarlier", WORKSPACE)
        self.assertIn("canMoveLater", WORKSPACE)

    def test_optional_beat_actions_keep_the_section_expanded(self) -> None:
        self.assertIn("chapterPlanOptionalBeatsOpen: false", WORKSPACE)
        self.assertIn("state.chapterPlanOptionalBeatsOpen = true", WORKSPACE)
        optional_section_tag = WORKSPACE.split(
            'id="chapter-optional-beats-section"', 1
        )[1].split(">", 1)[0]
        self.assertIn("state.chapterPlanOptionalBeatsOpen", optional_section_tag)
        preserving_renderer = WORKSPACE.split(
            "function renderChapterPlannerPreservingUi", 1
        )[1].split("function captureChapterPlannerDraft", 1)[0]
        self.assertIn(
            "restoreChapterPlannerDisclosureState(disclosureState)",
            preserving_renderer,
        )
        self.assertNotIn(
            "applyPlannerViewMode('chapter_planner')",
            preserving_renderer,
        )

    def test_suggestion_response_is_merged_without_recapturing_the_rerendered_dom(self) -> None:
        suggestion_handler = WORKSPACE.split(
            "async function suggestChapterBeats()", 1
        )[1].split("function updateChapterDirectionNextStep", 1)[0]
        self.assertEqual(
            suggestion_handler.count("captureChapterPlannerDraft();"),
            1,
        )
        self.assertIn("const requestedDraftKey = chapterDraftKey()", suggestion_handler)
        self.assertIn("state.chapterPlanBeatSuggestionsMessage", suggestion_handler)

    def test_optional_beat_ui_state_resets_when_the_author_changes_chapters(self) -> None:
        clear_handler = WORKSPACE.split(
            "function clearChapterPlannerDraft()", 1
        )[1].split("function markChapterPlannerDraftDirty", 1)[0]
        self.assertIn("state.chapterPlanBeatSuggestionsMessage = ''", clear_handler)
        self.assertIn("state.chapterPlanOptionalBeatsOpen = false", clear_handler)

    def test_related_events_are_distinguished_from_direction_and_beats(self) -> None:
        self.assertIn("Related Canon Events / Possible Next Directions", WORKSPACE)
        self.assertIn(
            "This does not set Chapter Development or create Optional Chapter Beats",
            WORKSPACE,
        )

    def test_unsaved_and_reopened_workflows_retain_direction_fields(self) -> None:
        self.assertIn("chapter_development: draft.chapter_development", WORKSPACE)
        self.assertIn("chapter_direction: draft.chapter_direction", WORKSPACE)
        self.assertIn("optional_beats: draft.optional_beats", WORKSPACE)
        self.assertIn("captureChapterPlannerDraft();", WORKSPACE)
        self.assertIn("Reopened chapter:", WORKSPACE)

    def test_location_flow_is_author_confirmed_saved_and_not_event_sequence(self) -> None:
        for expected in (
            'id="chapter-location-use"',
            'id="chapter-location-mode"',
            'data-chapter-location-role',
            'id="chapter-location-confirmed"',
            "location_flow: draft.location_flow",
            "location_flow: draft.location_flow || savedChapter.location_flow",
            "Canon Event Sequence orders selected Canon events; it does not define travel",
        ):
            self.assertIn(expected, WORKSPACE)

    def test_consistency_check_names_sections_and_save_then_update_workflow(self) -> None:
        for expected in (
            "Chapter Plan Consistency Check",
            "data-chapter-consistency-target",
            "Save Chapter Plan, then update Chapter Knowledge",
            "Chapter Selection Summary",
        ):
            self.assertIn(expected, WORKSPACE)

    def test_ordered_location_editor_supports_paths_repeated_stages_and_local_stops(self) -> None:
        for expected in (
            "data-chapter-location-path",
            "data-chapter-location-stage",
            "data-chapter-location-stage-place",
            "data-chapter-location-local-label",
            "data-chapter-location-parent",
            "data-chapter-location-traveler",
            "data-chapter-location-path-add",
            "data-chapter-location-stage-add",
            "data-chapter-location-stage-remove",
            "data-chapter-location-path-remove",
            "Add Movement Stage",
            "Add Traveller Path",
        ):
            self.assertIn(expected, WORKSPACE)


if __name__ == "__main__":
    unittest.main()
