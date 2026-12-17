from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.planning_guide.build_jax_planning_guide import JaxGuideBuilder  # noqa: E402


PROJECT = ROOT / "data" / "projects" / "sci-fi-test-templates-d6b26d13"


class JaxCompletePlanningGuideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.builder = JaxGuideBuilder(PROJECT)
        cls.books = cls.builder.build_books()

    def test_builds_ten_books_and_four_hundred_fifty_chapters(self) -> None:
        self.assertEqual(10, len(self.books))
        self.assertEqual(450, sum(len(book.chapters) for book in self.books))
        for book in self.books:
            self.assertEqual(45, len(book.chapters))
            self.assertEqual(list(range(1, 46)), [chapter.number for chapter in book.chapters])

    def test_protected_reveals_appear_once_in_authorized_book_and_order(self) -> None:
        placements: dict[str, tuple[int, int]] = {}
        for book in self.books:
            for chapter in book.chapters:
                if chapter.story_code and chapter.story_code.startswith("JAX-R"):
                    self.assertNotIn(chapter.story_code, placements)
                    placements[chapter.story_code] = (book.number, chapter.number)
        self.assertEqual({f"JAX-R{i:03d}" for i in range(1, 36)}, set(placements))
        for code, (book_number, _) in placements.items():
            self.assertEqual(self.builder.events[code]["available_from_book"], str(book_number))
        ordered = [placements[f"JAX-R{i:03d}"] for i in range(1, 36)]
        self.assertEqual(ordered, sorted(ordered))

    def test_characters_and_locations_resolve_to_canon(self) -> None:
        for book in self.books:
            for chapter in book.chapters:
                with self.subTest(book=book.number, chapter=chapter.number):
                    self.assertTrue(chapter.characters)
                    self.assertIn(chapter.location_id, self.builder.location_names)
                    for character_id in chapter.character_ids:
                        self.assertIn(character_id, self.builder.character_names)

    def test_protected_names_and_entities_do_not_leak_early(self) -> None:
        for book in self.books[:4]:
            text = "\n".join(chapter.as_text() for chapter in book.chapters)
            self.assertNotIn("Aris Thaxia", text)
        for book in self.books[:6]:
            text = "\n".join(chapter.as_text() for chapter in book.chapters)
            self.assertNotIn("PALISADE", text)
        book_five = self.books[4]
        reveal_chapter = next(c.number for c in book_five.chapters if c.story_code == "JAX-R012")
        before = "\n".join(c.as_text() for c in book_five.chapters if c.number < reveal_chapter)
        self.assertNotIn("Aris Thaxia", before)

    def test_connective_chapters_are_labeled_as_proposals(self) -> None:
        connective = [
            chapter
            for book in self.books
            for chapter in book.chapters
            if chapter.story_code is None
        ]
        self.assertGreater(len(connective), 350)
        self.assertTrue(all(chapter.authority == "Proposed connective chapter" for chapter in connective))

    def test_every_chapter_renders_the_planner_contract(self) -> None:
        required = (
            "**Planning authority.**",
            "**Continuity carried automatically.**",
            "**Characters.**",
            "**Location.**",
            "**POV type.**",
            "**POV selection.**",
            "**Copy into Generation Kickoff — Small starting instruction**",
            "**Copy into Optional chapter objective**",
            "**Assigned event.**",
            "**Event Board settings.**",
            "**Story Control selection.**",
            "**Copy into Optional restrictions — one restriction per line**",
        )
        for book in self.books:
            for chapter in book.chapters:
                text = chapter.as_text()
                with self.subTest(book=book.number, chapter=chapter.number):
                    for field in required:
                        self.assertIn(field, text)

    def test_html_has_complete_internal_navigation(self) -> None:
        rendered = self.builder.render_html(self.books)
        self.assertEqual(450, len(re.findall(r'<article class="chapter" id="book-\d{2}-chapter-\d{2}">', rendered)))
        self.assertIn('href="#book-01-chapter-01"', rendered)
        self.assertIn('href="#book-10-chapter-45"', rendered)
        self.assertIn("JAX: THE CASCADE", rendered)
        self.assertIn("The Jax Saga", rendered)
        for book_number in range(1, 11):
            toc_id = f'book-{book_number:02d}-toc'
            self.assertIn(f'id="{toc_id}"', rendered)
            self.assertEqual(
                45,
                rendered.count(
                    f'href="#{toc_id}">Return to TOC · Book {book_number}</a>'
                ),
            )
        self.assertNotIn('href="#series-contents">Return to TOC</a>', rendered)

    def test_html_uses_print_safe_sci_fi_palette(self) -> None:
        rendered = self.builder.render_html(self.books)
        self.assertIn("--sci-fi-navy: #010611", rendered)
        self.assertIn("--sci-fi-link: #00566b", rendered)
        self.assertIn("--sci-fi-violet: #5d46a8", rendered)
        self.assertIn("body { background: var(--sci-fi-paper)", rendered)
        self.assertIn(".chapter-number { display:block; color:var(--sci-fi-link)", rendered)
        self.assertNotIn("#78d8cd", rendered)
        self.assertNotIn("#aee9e1", rendered)


if __name__ == "__main__":
    unittest.main()
