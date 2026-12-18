from __future__ import annotations

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = (ROOT / "frontend" / "workspace.js").read_text(encoding="utf-8")
CSS = (ROOT / "frontend" / "workspace.css").read_text(encoding="utf-8")
THEMES = (ROOT / "frontend" / "assets" / "themes" / "themes.css").read_text(encoding="utf-8")


class ChapterPlannerVNextAccessibilityTests(unittest.TestCase):
    def test_legal_beat_ordering_has_keyboard_and_touch_controls(self) -> None:
        for expected in (
            'data-chapter-beat-move="earlier"',
            'data-chapter-beat-move="later"',
            'aria-label="Move beat earlier"',
            'aria-label="Move beat later"',
            "moveChapterBeat",
        ):
            self.assertIn(expected, WORKSPACE)

        self.assertIn("chapter-beat-position", WORKSPACE)

    def test_help_and_status_are_not_hover_only(self) -> None:
        self.assertIn('class="chapter-direction-help"', WORKSPACE)
        self.assertIn('role="status"', WORKSPACE)
        self.assertIn('aria-live="polite"', WORKSPACE)

    def test_beat_buttons_explain_their_actions_on_hover_and_keyboard_focus(self) -> None:
        for expected in (
            'data-tooltip="Moves this beat earlier',
            'data-tooltip="Moves this beat later',
            'data-tooltip="Removes this beat',
            'data-tooltip="Creates editable suggestions',
            'data-tooltip="Adds one blank, editable beat',
        ):
            self.assertIn(expected, WORKSPACE)
        self.assertIn('.chapter-beat-action[data-tooltip]', CSS)
        self.assertIn('.chapter-beat-action[data-tooltip]:focus-visible::after', CSS)

    def test_beat_buttons_do_not_trigger_a_second_native_title_tooltip(self) -> None:
        beat_buttons = re.findall(
            r'<button[^>]*class="[^"]*chapter-beat-action[^"]*"[^>]*>',
            WORKSPACE,
        )
        self.assertGreaterEqual(len(beat_buttons), 3)
        for button in beat_buttons:
            self.assertIn("data-tooltip=", button)
            self.assertNotIn(" title=", button)

    def test_theme_safe_and_narrow_viewport_styles_exist(self) -> None:
        self.assertIn(".chapter-direction-grid", CSS)
        self.assertIn(".chapter-beat-row", CSS)
        self.assertIn("@media (max-width: 760px)", CSS)
        self.assertIn("var(--", CSS)
        self.assertIn("--sci-fi-panel", THEMES)
        self.assertIn("--mystery-", THEMES)
        self.assertIn("--fantasy-", THEMES)
        self.assertIn(".chapter-beat-action", CSS)
        self.assertIn(".chapter-beat-use", CSS)
        self.assertIn('html[data-theme="sci-fi"] .chapter-beat-action', THEMES)

    def test_new_selectors_and_master_checkboxes_are_readable_in_every_theme(self) -> None:
        self.assertIn("#chapter-development-type", CSS)
        self.assertIn("#chapter-direction-shape", CSS)
        self.assertIn("color-scheme: dark", CSS)
        self.assertIn("margin-top: .9rem", CSS)
        self.assertIn('.chapter-beats-master input[type="checkbox"]', CSS)
        self.assertIn("flex: 0 0 auto", CSS)
        for theme in ("sci-fi", "mystery", "fantasy"):
            self.assertIn(
                f'html[data-theme="{theme}"] .chapter-development-card select',
                THEMES,
            )
            self.assertIn(
                f'html[data-theme="{theme}"] .chapter-location-flow-card select',
                THEMES,
            )


if __name__ == "__main__":
    unittest.main()
