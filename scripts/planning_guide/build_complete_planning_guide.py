from __future__ import annotations

import argparse
import copy
import html
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


APPROVED_CHAPTER_3_KICKOFF = (
    'Open with "Roadside news" as an immediate scene. A monk on the road speaks of a '
    "Frankish king whose power keeps widening beyond the mountains. Let the rumour of "
    "Frankish power draw people onto the path Luca has just lost. Keep the opening in "
    "Luca's present experience and move into explanation only after a concrete action, "
    "observation, or interruption."
)

CONTINUITY_NOTICE = (
    "**Continuity carried automatically.** Italus uses the latest accepted previous-chapter "
    "continuity when Chapter Knowledge is prepared. Confirm the preceding chapter is accepted; "
    "do not paste an earlier draft into the planner."
)


@dataclass
class Chapter:
    number: int
    title: str
    text: str


@dataclass
class Book:
    number: int
    title: str
    filename: str
    prefix: str
    chapters: list[Chapter] = field(default_factory=list)
    suffix: str = ""


class GuideBuilder:
    _chapter_pattern = re.compile(
        r'(?m)^<a id="chapter-(\d{2})"></a>\s*\n\s*^### Chapter \d{2} · (.+?)\s*$'
    )
    _scene_pattern = re.compile(
        r"(?m)^\*\*Canon scene option\.\*\*\s+"
        r"(?P<scene>S\d+)\s+·\s+(?P<kind>[^·\n]+?)\s+·\s+(?P<location>.+?)\.\s+Use this setting.*$"
    )
    _location_pattern = re.compile(
        r"(?m)^\*\*Location\.\*\*\s+Select (?P<name>.+?) \(`(?P<id>loc_[0-9a-f]+)`\)\.?.*$"
    )
    _kickoff_pattern = re.compile(
        r"(?ms)(\*\*Copy into Generation Kickoff — Small starting instruction\*\*\s*\n\s*```text\n)"
        r"(.*?)"
        r"(\n```)",
    )

    def __init__(self, source_dir: Path, canon_path: Path, book_scope_path: Path) -> None:
        self.source_dir = Path(source_dir)
        self.canon_path = Path(canon_path)
        self.book_scope_path = Path(book_scope_path)
        self.location_ids = self._load_location_ids()

    def _load_location_ids(self) -> dict[str, str]:
        found: dict[str, str] = {}

        def visit(value: object) -> None:
            if isinstance(value, dict):
                name = value.get("name") or value.get("label")
                internal_id = value.get("internal_id") or value.get("record_id")
                if isinstance(name, str) and isinstance(internal_id, str) and internal_id.startswith("loc_"):
                    found.setdefault(name.casefold(), internal_id)
                for child in value.values():
                    visit(child)
            elif isinstance(value, list):
                for child in value:
                    visit(child)

        for path in (self.canon_path, self.book_scope_path):
            visit(json.loads(path.read_text(encoding="utf-8")))
        return found

    def load_books(self) -> list[Book]:
        books: list[Book] = []
        for path in sorted(self.source_dir.glob("Book-*.md")):
            text = path.read_text(encoding="utf-8")
            heading = re.search(r"(?m)^# Book (\d+) · (.+)$", text)
            if not heading:
                raise ValueError(f"Book heading is missing from {path}")
            matches = list(self._chapter_pattern.finditer(text))
            if not matches:
                raise ValueError(f"No chapters found in {path}")
            suffix_start = text.find("\n## Selection key", matches[-1].end())
            if suffix_start < 0:
                suffix_start = len(text)
            chapters: list[Chapter] = []
            for index, match in enumerate(matches):
                end = matches[index + 1].start() if index + 1 < len(matches) else suffix_start
                chapters.append(
                    Chapter(
                        number=int(match.group(1)),
                        title=match.group(2).strip(),
                        text=text[match.start():end].rstrip() + "\n",
                    )
                )
            books.append(
                Book(
                    number=int(heading.group(1)),
                    title=heading.group(2).strip(),
                    filename=path.name,
                    prefix=text[:matches[0].start()].rstrip() + "\n\n",
                    chapters=chapters,
                    suffix=text[suffix_start:].lstrip("\n"),
                )
            )
        return books

    def _canonical_location(self, proposed: str) -> tuple[str, str]:
        cleaned = proposed.strip().rstrip(".")
        location_id = self.location_ids.get(cleaned.casefold())
        if location_id:
            return cleaned, location_id
        normalized = re.sub(r"[^a-z0-9]+", " ", cleaned.casefold()).strip()
        for name, candidate_id in self.location_ids.items():
            if re.sub(r"[^a-z0-9]+", " ", name).strip() == normalized:
                return cleaned, candidate_id
        raise ValueError(f"No canonical location ID found for {proposed!r}")

    def _chapter_location(self, text: str, active: tuple[str, str] | None) -> tuple[str, str]:
        explicit = self._location_pattern.search(text)
        if explicit:
            return self._canonical_location(explicit.group("name"))
        scene = self._scene_pattern.search(text)
        if scene:
            return self._canonical_location(scene.group("location"))
        if active:
            return active
        names = sorted(self.location_ids, key=len, reverse=True)
        folded = text.casefold()
        for folded_name in names:
            if len(folded_name) >= 8 and folded_name in folded:
                return self._canonical_location(folded_name)
        return self._canonical_location("Pollino / Southern Italy")

    @staticmethod
    def _replace_continuity(text: str, chapter_number: int) -> str:
        prior = re.compile(r"(?m)^\*\*Optional previous-chapter ending context\.\*\*.*$")
        if prior.search(text):
            return prior.sub(CONTINUITY_NOTICE, text, count=1)
        notice = CONTINUITY_NOTICE
        if chapter_number == 1:
            notice = (
                "**Continuity carried automatically.** This is the book's opening chapter. Italus uses the "
                "approved prior-book handoff when one exists; no draft passage is pasted into the planner."
            )
        heading = re.compile(r"(?m)^(### Chapter \d{2} · .+)$")
        return heading.sub(r"\1\n\n" + notice, text, count=1)

    @staticmethod
    def _ensure_characters(text: str) -> str:
        if "**Characters.**" in text:
            return text
        participants = re.search(r"(?m)^\*\*Participants and POV\.\*\*\s+(.+)$", text)
        if not participants:
            raise ValueError("Characters field is missing")
        participant_text = participants.group(1).split(" Restrained third-person", 1)[0].strip()
        line = f"**Characters.** {participant_text}"
        return text[: participants.start()] + line + "\n\n" + text[participants.start() :]

    @staticmethod
    def _replace_or_insert_location(text: str, location: tuple[str, str]) -> str:
        line = f"**Location.** Select {location[0]} (`{location[1]}`). Use this as the chapter's active setting."
        existing = re.compile(r"(?m)^\*\*Location\.\*\*.*$")
        if existing.search(text):
            return existing.sub(line, text, count=1)
        characters = re.compile(r"(?m)^(\*\*Characters\.\*\*.*)$")
        if not characters.search(text):
            raise ValueError("Characters field is missing")
        return characters.sub(r"\1\n\n" + line, text, count=1)

    @staticmethod
    def _normalize_assigned_event(text: str) -> str:
        return re.sub(
            r"(?m)^\*\*Existing assigned events, in order\.\*\*",
            "**Assigned event.**",
            text,
            count=1,
        )

    @staticmethod
    def _canon_framing(text: str) -> tuple[str, str, str] | None:
        match = GuideBuilder._scene_pattern.search(text)
        if not match:
            return None
        return match.group("scene"), match.group("kind").strip(), match.group("location").strip()

    @classmethod
    def _replace_canon_scene(cls, text: str) -> str:
        match = cls._scene_pattern.search(text)
        if not match:
            return text
        replacement = (
            f"**Canon framing.** {match.group('scene')} · {match.group('kind').strip()} · "
            f"{match.group('location').strip()} — represented by the selected event and location and "
            "incorporated into the kickoff above."
        )
        return text[: match.start()] + replacement + text[match.end() :]

    @classmethod
    def _replace_kickoff(
        cls,
        text: str,
        framing: tuple[str, str, str] | None,
        *,
        book_number: int,
        chapter_number: int,
    ) -> str:
        match = cls._kickoff_pattern.search(text)
        if not match:
            raise ValueError(f"Generation Kickoff is missing from Book {book_number}, Chapter {chapter_number}")
        current = " ".join(match.group(2).split())
        if book_number == 1 and chapter_number == 3:
            revised = APPROVED_CHAPTER_3_KICKOFF
        elif framing:
            _, kind, location = framing
            directive = f"Stage the assigned historical beat as {kind} in {location}."
            revised = current if current.startswith(directive) else f"{directive} {current}"
        else:
            revised = current
        return text[: match.start(2)] + revised + text[match.end(2) :]

    def revise_books(self, books: Iterable[Book]) -> list[Book]:
        revised_books = copy.deepcopy(list(books))
        for book in revised_books:
            active_location: tuple[str, str] | None = None
            for chapter in book.chapters:
                framing = self._canon_framing(chapter.text)
                active_location = self._chapter_location(chapter.text, active_location)
                text = self._replace_continuity(chapter.text, chapter.number)
                text = self._ensure_characters(text)
                text = self._replace_or_insert_location(text, active_location)
                text = self._normalize_assigned_event(text)
                text = self._replace_kickoff(
                    text,
                    framing,
                    book_number=book.number,
                    chapter_number=chapter.number,
                )
                text = self._replace_canon_scene(text)
                if book.number == 1 and chapter.number == 3:
                    text = re.sub(r"(?m)^\*\*Characters\.\*\* Luca\.$", "**Characters.** Luca only.", text)
                chapter.text = text
        return revised_books

    @staticmethod
    def _inline_markdown(value: str) -> str:
        escaped = html.escape(value.strip())
        escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
        escaped = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', escaped)
        return escaped

    @classmethod
    def _markdown_fragment(cls, source: str) -> str:
        output: list[str] = []
        paragraph: list[str] = []
        bullets: list[str] = []
        code_lines: list[str] = []
        in_code = False

        def flush_paragraph() -> None:
            if paragraph:
                output.append(f"<p>{cls._inline_markdown(' '.join(paragraph))}</p>")
                paragraph.clear()

        def flush_bullets() -> None:
            if bullets:
                output.append("<ul>" + "".join(f"<li>{cls._inline_markdown(x)}</li>" for x in bullets) + "</ul>")
                bullets.clear()

        for raw in source.splitlines():
            line = raw.rstrip()
            if line.startswith("```"):
                flush_paragraph()
                flush_bullets()
                if in_code:
                    output.append(f'<pre class="copy-block">{html.escape(chr(10).join(code_lines))}</pre>')
                    code_lines.clear()
                    in_code = False
                else:
                    in_code = True
                continue
            if in_code:
                code_lines.append(line)
                continue
            if not line.strip():
                flush_paragraph()
                flush_bullets()
                continue
            if line.startswith("[") and ("Chapter navigation" in line or "Series guide" in line):
                flush_paragraph()
                flush_bullets()
                continue
            if line.startswith("<a id=") or line.startswith("### Chapter"):
                continue
            if line.startswith("- "):
                flush_paragraph()
                bullets.append(line[2:])
                continue
            flush_bullets()
            paragraph.append(line)
        flush_paragraph()
        flush_bullets()
        return "\n".join(output)

    @classmethod
    def render_html(cls, books: Iterable[Book]) -> str:
        books = list(books)
        toc_books: list[str] = []
        body: list[str] = []
        for book in books:
            chapter_links = "".join(
                f'<li><a href="#book-{book.number:02d}-chapter-{chapter.number:02d}">'
                f'{chapter.number:02d}. {html.escape(chapter.title)}</a></li>'
                for chapter in book.chapters
            )
            toc_books.append(
                f'<section class="toc-book"><h2><a href="#book-{book.number:02d}">Book {book.number} · '
                f'{html.escape(book.title)}</a></h2><ol>{chapter_links}</ol></section>'
            )
            planner_match = re.search(
                r"(?ms)^## Book Planner\s*(.*?)(?=^<a id=\"chapter-navigation\")",
                book.prefix,
            )
            planner = cls._markdown_fragment(planner_match.group(1) if planner_match else "")
            body.append(
                f'<section class="book" id="book-{book.number:02d}">'
                f'<header class="book-title"><span>Book {book.number}</span><h1>{html.escape(book.title)}</h1></header>'
                f'<section class="book-planner"><h2>Book Planner</h2>{planner}</section>'
                f'<section class="book-chapter-index"><h2>Chapter navigation</h2><ol>{chapter_links}</ol></section>'
                "</section>"
            )
            for chapter in book.chapters:
                body.append(
                    f'<article class="chapter" id="book-{book.number:02d}-chapter-{chapter.number:02d}">'
                    f'<nav><a href="#series-contents">Series contents</a> · '
                    f'<a href="#book-{book.number:02d}">Book {book.number}</a></nav>'
                    f'<div class="chapter-number">Book {book.number} · Chapter {chapter.number:02d}</div>'
                    f'<h2>{html.escape(chapter.title)}</h2>'
                    f'{cls._markdown_fragment(chapter.text)}'
                    "</article>"
                )
        css = """
@page { size: Letter; margin: 0.55in 0.62in 0.62in; }
* { box-sizing: border-box; }
html { color: #251d18; background: #f3eee4; }
body { margin: 0; font-family: Georgia, 'Times New Roman', serif; font-size: 10.2pt; line-height: 1.38; }
a { color: #73491f; text-decoration: none; }
.cover { min-height: 9.6in; display: flex; flex-direction: column; justify-content: center; text-align: center; page-break-after: always; padding: 0.6in; background: #17362e; color: #fff7e6; }
.cover .eyebrow, .chapter-number, .book-title span { text-transform: uppercase; letter-spacing: .16em; color: #d7ae63; font: 700 9pt Arial, sans-serif; }
.cover h1 { font-size: 34pt; line-height: 1.06; margin: .2in 0; }
.cover p { font-size: 14pt; }
.contents { page-break-after: always; padding: 0.1in; }
.contents > h1 { color: #17362e; border-bottom: 2px solid #d7ae63; padding-bottom: .08in; }
.toc-book { break-inside: avoid; margin-bottom: .18in; }
.toc-book h2 { font-size: 14pt; margin: 0 0 .05in; }
.toc-book ol, .book-chapter-index ol { columns: 2; column-gap: .28in; margin: 0; padding-left: .28in; }
.toc-book li, .book-chapter-index li { break-inside: avoid; margin: 0 0 .025in; }
.book { page-break-before: always; }
.book-title { background: #17362e; color: #fff7e6; padding: .28in; margin: -.05in 0 .22in; border-bottom: 4px solid #d7ae63; }
.book-title h1 { margin: .04in 0 0; font-size: 25pt; }
.book-planner, .book-chapter-index { border: 1px solid #c8b28b; background: #fffdf8; border-radius: 8px; padding: .18in; margin-bottom: .2in; }
.book-planner h2, .book-chapter-index h2 { margin-top: 0; color: #17362e; }
.chapter { page-break-before: always; padding: .03in; }
.chapter nav { text-align: right; font: 8.5pt Arial, sans-serif; color: #725c46; }
.chapter h2 { font-size: 22pt; color: #17362e; margin: .06in 0 .2in; padding-bottom: .08in; border-bottom: 3px double #d7ae63; }
.chapter p { margin: 0 0 .12in; }
.chapter strong { color: #634018; }
.chapter code { font: 8.5pt Consolas, monospace; overflow-wrap: anywhere; }
.copy-block { white-space: pre-wrap; font: 9.2pt/1.42 Consolas, 'Courier New', monospace; background: #f5efe2; border: 1px solid #b7965e; border-left: 5px solid #d7ae63; padding: .12in; margin: .07in 0 .16in; break-inside: avoid; }
.chapter p, .chapter li { orphans: 3; widows: 3; }
"""
        return (
            "<!doctype html><html><head><meta charset=\"utf-8\"><title>Italus Saga Complete Planning Guide</title>"
            f"<style>{css}</style></head><body>"
            '<section class="cover"><div class="eyebrow">Italus Narrative Studio</div>'
            "<h1>The Italus Saga<br>Complete Planning Guide</h1>"
            "<p>11 books · 440 chapter-planning entries</p>"
            "<p>Revised 10 December 2026</p></section>"
            '<section class="contents" id="series-contents"><h1>Series contents</h1>'
            + "".join(toc_books)
            + "</section>"
            + "".join(body)
            + "</body></html>"
        )

    @staticmethod
    def write_markdown(books: Iterable[Book], start_here: str, output_dir: Path) -> None:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "00-Start-here.md").write_text(start_here, encoding="utf-8")
        for book in books:
            content = book.prefix + "\n".join(chapter.text.rstrip() for chapter in book.chapters)
            if book.suffix:
                content += "\n\n" + book.suffix.rstrip()
            (output_dir / book.filename).write_text(content.rstrip() + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the revised Italus Saga planning guide.")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--canon", type=Path, required=True)
    parser.add_argument("--book-scope", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    builder = GuideBuilder(args.source, args.canon, args.book_scope)
    books = builder.revise_books(builder.load_books())
    start_here = (args.source / "00-Start-here.md").read_text(encoding="utf-8")
    start_here = start_here.replace(
        "**Optional previous-chapter ending context** — paste the final accepted prior ending or a concise continuity reminder before preparing Chapter Knowledge.",
        "**Continuity carried automatically** — Italus uses the latest accepted previous-chapter continuity when Chapter Knowledge is prepared; do not paste an earlier draft.",
    )
    start_here = re.sub(
        r"(?m)^- \*\*Optional previous-chapter ending context\*\*.*$",
        "- **Continuity carried automatically** confirms that Italus uses the latest accepted prior chapter when preparing Chapter Knowledge.",
        start_here,
    )
    builder.write_markdown(books, start_here, args.output / "source")
    (args.output / "Italus-Saga-Complete-Planning-Guide-Revised.html").write_text(
        builder.render_html(books),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
