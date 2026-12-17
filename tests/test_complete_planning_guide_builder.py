from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.planning_guide.build_complete_planning_guide import (  # noqa: E402
    APPROVED_CHAPTER_3_KICKOFF,
    GuideBuilder,
)


SOURCE = Path(
    r"C:\Users\jajanson\.codex\visualizations\2026\11\20"
    r"\01a1f9c3-b1c6-7170-a492-3be677f80946\Italus_Saga_Planning_Guide"
)
CANON = ROOT / "data" / "projects" / "italus-saga" / "canon" / "author_canon.json"
BOOK_SCOPE = ROOT / "data" / "projects" / "italus-saga" / "book_scope.json"


class CompletePlanningGuideBuilderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.builder = GuideBuilder(SOURCE, CANON, BOOK_SCOPE)
        cls.books = cls.builder.load_books()
        cls.revised = cls.builder.revise_books(cls.books)

    def test_parses_all_books_and_chapters(self) -> None:
        self.assertEqual(11, len(self.books))
        self.assertEqual(440, sum(len(book.chapters) for book in self.books))
        self.assertEqual(list(range(1, 12)), [book.number for book in self.books])
        for book in self.books:
            self.assertEqual(list(range(1, 41)), [chapter.number for chapter in book.chapters])

    def test_every_revised_chapter_exposes_only_real_planner_fields(self) -> None:
        required = (
            "**Continuity carried automatically.**",
            "**Characters.**",
            "**Location.**",
            "**POV type.**",
            "**Omniscient interior style.**",
            "**POV selection.**",
            "**Copy into Generation Kickoff — Small starting instruction**",
            "**Copy into Optional chapter objective**",
            "**Assigned event.**",
            "**Event Board settings.**",
            "**Story Control selection.**",
            "**Copy into Optional restrictions — one restriction per line**",
        )
        for book in self.revised:
            for chapter in book.chapters:
                with self.subTest(book=book.number, chapter=chapter.number):
                    for field in required:
                        self.assertIn(field, chapter.text)
                    self.assertNotIn("**Optional previous-chapter ending context.**", chapter.text)
                    self.assertNotIn("**Canon scene option.**", chapter.text)

    def test_chapter_three_matches_approved_contract(self) -> None:
        chapter = self.revised[0].chapters[2]
        self.assertIn("**Characters.** Luca only.", chapter.text)
        self.assertRegex(chapter.text, r"\*\*Location\.\*\* Select Calabria uplands \(`loc_[0-9a-f]+`\)\.")
        self.assertIn("**Story Control selection.** Leave all Story Control checkboxes empty", chapter.text)
        self.assertIn("**Canon framing.** S004 · rumor · Calabria uplands", chapter.text)
        self.assertIn(APPROVED_CHAPTER_3_KICKOFF, chapter.text)

    def test_each_location_name_uses_its_canonical_id_when_known(self) -> None:
        for book in self.revised:
            for chapter in book.chapters:
                match = re.search(r"\*\*Location\.\*\* Select (.+?) \(`(loc_[0-9a-f]+)`\)\.", chapter.text)
                with self.subTest(book=book.number, chapter=chapter.number):
                    self.assertIsNotNone(match)
                    name, location_id = match.groups()
                    self.assertEqual(self.builder.location_ids[name.casefold()], location_id)

    def test_rendered_html_has_complete_linked_navigation(self) -> None:
        rendered = self.builder.render_html(self.revised)
        self.assertEqual(440, len(re.findall(r'<article class="chapter" id="book-\d{2}-chapter-\d{2}">', rendered)))
        self.assertIn('href="#book-01-chapter-03"', rendered)
        self.assertIn('href="#book-11-chapter-40"', rendered)
        self.assertIn("Book 1 · Italus - The Lightening Tree", rendered)
        self.assertIn("Book 11 · The Last Guardian", rendered)
        self.assertIn("copy-block", rendered)
        self.assertNotIn("Optional previous-chapter ending context", rendered)


if __name__ == "__main__":
    unittest.main()
