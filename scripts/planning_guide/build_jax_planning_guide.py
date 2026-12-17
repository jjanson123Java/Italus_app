from __future__ import annotations

import argparse
import html
import json
import re
from dataclasses import dataclass
from pathlib import Path


CHAPTER_BEATS = (
    "First Signal", "Residual Cost", "Fault Line", "Unwanted Witness", "Controlled Entry",
    "Missing Context", "Second Version", "Compromised Route", "The Price of Access",
    "False Certainty", "A Narrow Test", "Counter-Evidence", "The Human Cost",
    "Boundary Condition", "An Unquiet Ally", "The Wrong Explanation", "Chain of Custody",
    "A Useful Lie", "The Cost of Delay", "Two Accounts", "Hidden Dependency", "The Refusal",
    "Reconstructed Scene", "The Thing Preserved", "Midpoint Choice", "Pressure from Outside",
    "An Internal Vote", "No Clean Exit", "Evidence Under Load", "A Better Question",
    "The Line That Moves", "Someone Else's Memory", "Containment Failure", "A Bounded Truth",
    "The Cost of Proof", "What Survives", "The Unwanted Answer", "A Public Consequence",
    "The Last Safe Assumption", "Terms of Contact", "The Choice Withheld", "The Open Gate",
    "What Cannot Be Owned", "The Answer That Remains", "A New Boundary",
)

MISSION_PRESSURES = (
    "selective memory recovery", "AI smuggling", "AI identity recovery", "consent-record extraction",
    "corporate evidence theft", "autonomy-key recovery", "control-system removal",
    "rescue of a confined machine intelligence", "neural forensic reconstruction",
    "bounded high-level AI intrusion",
)

BOOK_BLUEPRINTS = (
    {
        "title": "JAX: THE CASCADE", "motif": "Cascade",
        "question": "what remains of a person after a catastrophic extraction",
        "arc": "Survive the extraction catastrophe, establish Zero's continuous presence, and begin an evidence-led investigation without resolving the woman's identity or Zero's ontology.",
        "cast": ["Jamez “Jax” Jaxx-0n", "Zero Jack", "Tala Renn", "Dr. Nika Sorell", "Nahla Quen", "Tamsin Rho"],
        "locations": ["Jax Primary Operational Base — proper name TBD", "Cypher-Slick District", "Ada Prime"],
        "anchors": {1: "JAX-E003", 2: "JAX-E004", 7: "JAX-E005", 12: "JAX-E006", 18: "JAX-E001", 24: "JAX-E002", 36: "JAX-R001", 44: "JAX-R002"},
    },
    {
        "title": "THE CONSENT GHOST", "motif": "Consent",
        "question": "whether consent can be proved when memory itself is contested",
        "arc": "Follow the protected marks into an institutional evidence chain while separating memory, provenance, law, and moral responsibility.",
        "cast": ["Jamez “Jax” Jaxx-0n", "Zero Jack", "Sariel Vale", "Vexa Mor", "Ivo Serrat", "Dr. Nika Sorell"],
        "locations": ["Palimpsest Hub", "Sapience Forum", "Jax Primary Operational Base — proper name TBD"],
        "anchors": {15: "JAX-R003", 39: "JAX-R004"},
    },
    {
        "title": "ZERO JACK", "motif": "Zero",
        "question": "whether a co-conscious survival construct can become a moral participant",
        "arc": "Test Zero's continuity, Dara's evidence, and the first negotiated boundaries of the Gate Protocol without prematurely settling identity or ownership.",
        "cast": ["Jamez “Jax” Jaxx-0n", "Zero Jack", "Dara Vext", "Leona Kess", "CONCORDANCE", "Issac Dupont", "Keir Ashen"],
        "locations": ["Anode Delta", "Jax Primary Operational Base — proper name TBD", "Palimpsest Hub"],
        "anchors": {16: "JAX-R005", 29: "JAX-R006", 36: "JAX-E007", 42: "JAX-R007"},
    },
    {
        "title": "THE WOMAN BEFORE", "motif": "Provenance",
        "question": "who the failed-extraction woman was before she became a mystery",
        "arc": "Move from external recurrence to prior professional familiarity, client status, bounded consent evidence, and a verified survival trail.",
        "cast": ["Jamez “Jax” Jaxx-0n", "Zero Jack", "Unnamed Failed-Extraction Woman (name TBD)", "ORISON", "SABLE", "Dr. Seraphina Marr", "VANTA"],
        "locations": ["Palimpsest Hub", "Minerva Bay", "Jax Primary Operational Base — proper name TBD"],
        "anchors": {4: "JAX-R008", 15: "JAX-R009", 29: "JAX-R010", 42: "JAX-R011"},
    },
    {
        "title": "ARIS", "motif": "Continuity",
        "question": "whether a survivor can reclaim identity without being reduced to recovered data",
        "arc": "Verify Aris's name and survivor continuity, reconstruct consent and the mixed Zero outcome, authenticate one bounded foreign memory, and separate the personal catastrophe from the Tacit inquiry.",
        "cast": ["Jamez “Jax” Jaxx-0n", "Zero Jack", "Unnamed Failed-Extraction Woman (name TBD)", "Aris Thaxia", "Sariel Vale", "Dr. Nika Sorell"],
        "locations": ["Palimpsest Hub", "Sapience Forum", "Minerva Bay"],
        "anchors": {5: "JAX-R012", 14: "JAX-R013", 28: "JAX-R014", 35: "JAX-R015", 43: "JAX-R016"},
    },
    {
        "title": "FAR LANTERN", "motif": "Departure",
        "question": "how investigators can pursue machine-civilization evidence without surrendering individual agency",
        "arc": "Form the Jax-Aris investigation, charter Far Lantern, authenticate independent Tacit branches, and prove branch divergence without treating one process as the whole Array.",
        "cast": ["Jamez “Jax” Jaxx-0n", "Zero Jack", "Aris Thaxia", "Captain Samira Kade", "Chief Engineer Daro Kest", "Navigator Sienne Orra", "Commander Rhea Tal", "Toren Orin", "Azira Sol"],
        "locations": ["Lovelace Orbital Transfer Ring", "Far Lantern — shipboard operational environment", "Kestrel Reach Habitat"],
        "anchors": {1: "JAX-E008", 5: "JAX-E009", 12: "JAX-R017", 28: "JAX-R018", 42: "JAX-R019"},
    },
    {
        "title": "PALISADE", "motif": "Planetary Mind",
        "question": "whether greater coordination grants legitimate authority",
        "arc": "Use PALISADE as a bounded comparison for planetary cognition, expose machine political plurality, and establish authentic branch disagreement.",
        "cast": ["Jamez “Jax” Jaxx-0n", "Zero Jack", "Aris Thaxia", "PALISADE", "Premier Alina Vos", "Azira Sol", "Toren Orin"],
        "locations": ["Vespera Civic Continuity Forum", "Far Lantern — shipboard operational environment", "Kestrel Reach Habitat"],
        "anchors": {1: "JAX-E010", 12: "JAX-R020", 28: "JAX-R021", 42: "JAX-R022"},
    },
    {
        "title": "THE EVIDENCE WAR", "motif": "Evidence",
        "question": "whether institutional truth can survive unequal power and distributed responsibility",
        "arc": "Move the inquiry into lawful public evidence, prove corporate entanglement and a broader pattern, then force Jax and Zero to confront their conflicting interpretations.",
        "cast": ["Jamez “Jax” Jaxx-0n", "Zero Jack", "Aris Thaxia", "Sariel Vale", "Toren Orin", "Magistrate Ilyra Kest", "Rhiannon Z'Nix", "Marcell Deyne"],
        "locations": ["Interplanetary Cognition Tribunal Forum", "Palimpsest Hub", "Far Lantern — shipboard operational environment"],
        "anchors": {1: "JAX-E011", 12: "JAX-R023", 28: "JAX-R024", 42: "JAX-R025"},
    },
    {
        "title": "THE CONTACT GATE", "motif": "Contact",
        "question": "whether contact remains consensual when one side operates at civilization scale",
        "arc": "Authenticate a bounded Tacit contact, establish a first response, use Zero's translation advantage without mythologizing him, negotiate boundaries, and receive one bounded directive.",
        "cast": ["Jamez “Jax” Jaxx-0n", "Zero Jack", "Aris Thaxia", "PALISADE", "Toren Orin", "Commander Rhea Tal"],
        "locations": ["Array Contact Isolation Lab", "Far Lantern — shipboard operational environment", "Vespera Civic Continuity Forum"],
        "anchors": {8: "JAX-R026", 18: "JAX-R027", 28: "JAX-R028", 35: "JAX-R029", 42: "JAX-R030"},
    },
    {
        "title": "CHOICE WITHOUT END", "motif": "Choice",
        "question": "how civilizations preserve meaningful alternatives after contact",
        "arc": "Translate bounded contact into law, preserve refusal and coexistence options, give Aris a public boundary-setting role, expose remaining hidden actors, and end with freedom as maintained practice rather than final settlement.",
        "cast": ["Jamez “Jax” Jaxx-0n", "Zero Jack", "Aris Thaxia", "Toren Orin", "Magistrate Ilyra Kest", "Rhiannon Z'Nix", "PALISADE"],
        "locations": ["Interplanetary Cognition Tribunal Forum", "Vespera Civic Continuity Forum", "Far Lantern — shipboard operational environment"],
        "anchors": {1: "JAX-E012", 9: "JAX-R031", 18: "JAX-R032", 27: "JAX-R033", 36: "JAX-R034", 44: "JAX-R035"},
    },
)

ANCHOR_TITLES = {
    "JAX-E001": "A Career Built on Residue", "JAX-E002": "The Survival Partition",
    "JAX-E003": "The Extraction Fails", "JAX-E004": "Zero Takes Control",
    "JAX-E005": "The Broken Ouro Circuit", "JAX-E006": "The Null Seraph Reputation",
    "JAX-E007": "The Gate Protocol", "JAX-E008": "The Joint Inquiry",
    "JAX-E009": "Far Lantern Chartered", "JAX-E010": "The PALISADE Inquiry",
    "JAX-E011": "The Public Evidence Case", "JAX-E012": "The Choice Framework",
    "JAX-R001": "Marks Under Other Light", "JAX-R002": "The Credential Without a Name",
    "JAX-R003": "A Matching Geometry", "JAX-R004": "The First External Trace",
    "JAX-R005": "Dara's Calibration", "JAX-R006": "The Woman in the Residue",
    "JAX-R007": "Zero Before the Catastrophe", "JAX-R008": "The Off-World Recurrence",
    "JAX-R009": "Prior Professional Contact", "JAX-R010": "The Client Contract",
    "JAX-R011": "A Survival Trail", "JAX-R012": "Her Name Is Aris",
    "JAX-R013": "The Coherent Survivor", "JAX-R014": "Consent After Catastrophe",
    "JAX-R015": "Someone Else's Memory", "JAX-R016": "The Tacit Designation",
    "JAX-R017": "Independent Branches", "JAX-R018": "No Central Speaker",
    "JAX-R019": "Branches Diverge", "JAX-R020": "A Planetary Person",
    "JAX-R021": "Machine Political Plurality", "JAX-R022": "Authentic Disagreement",
    "JAX-R023": "Institutional Entanglement", "JAX-R024": "The Broader Pattern",
    "JAX-R025": "Jax and Zero Disagree", "JAX-R026": "The Local Tacit Process",
    "JAX-R027": "The First Response", "JAX-R028": "Zero Translates",
    "JAX-R029": "Boundaries of Contact", "JAX-R030": "The Bounded Directive",
    "JAX-R031": "Law After Contact", "JAX-R032": "Several Valid Futures",
    "JAX-R033": "Aris Sets the Boundary", "JAX-R034": "The Remaining Actors",
    "JAX-R035": "Freedom Requires Maintenance",
}


@dataclass(frozen=True)
class ChapterPlan:
    number: int
    title: str
    authority: str
    character_ids: tuple[str, ...]
    characters: tuple[str, ...]
    location_id: str
    location_name: str
    pov_character: str
    kickoff: str
    objective: str
    story_code: str | None
    event_board: str
    story_control: str
    restrictions: tuple[str, ...]

    def as_text(self) -> str:
        assigned = self.story_code or "Leave empty. This is a proposed connective chapter, not a new canon event."
        character_text = ", ".join(
            f"{name} (`{character_id}`)"
            for name, character_id in zip(self.characters, self.character_ids)
        )
        restrictions = "\n".join(self.restrictions)
        return f"""<a id="chapter-{self.number:02d}"></a>

### Chapter {self.number:02d} · {self.title}

**Planning authority.** {self.authority}.

**Continuity carried automatically.** Italus uses the latest accepted previous-chapter continuity when Chapter Knowledge is prepared. Do not paste an earlier draft.

**Characters.** {character_text}.

**Location.** Select {self.location_name} (`{self.location_id}`).

**POV type.** Third-Person Limited.

**POV selection.** Select {self.pov_character} for interior access. Keep other participants external unless this chapter explicitly authorizes a clearly signaled viewpoint shift.

**Copy into Generation Kickoff — Small starting instruction**

```text
{self.kickoff}
```

**Copy into Optional chapter objective**

```text
{self.objective}
```

**Assigned event.** {assigned.rstrip('.')}.

**Event Board settings.** {self.event_board}

**Story Control selection.** {self.story_control}

**Copy into Optional restrictions — one restriction per line**

```text
{restrictions}
```
"""


@dataclass(frozen=True)
class BookPlan:
    number: int
    title: str
    motif: str
    question: str
    arc: str
    chapters: tuple[ChapterPlan, ...]


class JaxGuideBuilder:
    def __init__(self, project_dir: Path) -> None:
        self.project_dir = Path(project_dir)
        self.manifest = json.loads((self.project_dir / "project_manifest.json").read_text(encoding="utf-8"))
        self.canon = json.loads((self.project_dir / "canon" / "author_canon.json").read_text(encoding="utf-8"))
        records = self.canon["sections"]
        characters = records["character_bible"]["records"]["characters"]
        locations = records["world_bible"]["records"]["locations"]
        events = records["timeline_event_ledger"]["records"]["events"]
        self.character_by_name = {item["name"]: item for item in characters}
        self.character_names = {item["internal_id"]: item["name"] for item in characters}
        self.location_by_name = {item["name"]: item for item in locations}
        self.location_names = {item["internal_id"]: item["name"] for item in locations}
        self.events = {item["story_code"]: item for item in events}

    @staticmethod
    def _phase(chapter: int) -> str:
        if chapter <= 9:
            return "Opening"
        if chapter <= 18:
            return "Escalation"
        if chapter <= 27:
            return "Midpoint"
        if chapter <= 36:
            return "Crisis"
        return "Climax / Denouement"

    @staticmethod
    def _compact_sentence(value: str) -> str:
        first = re.split(r"\n\s*\n|(?<=[.!?])\s+", value.strip())[0]
        return " ".join(first.split())

    def _character_ids(self, names: list[str], book_number: int, chapter_number: int, story_code: str | None) -> tuple[str, ...]:
        selected = list(names[:3])
        if story_code:
            for character_id in self.events[story_code].get("characters_present", []):
                name = self.character_names.get(character_id)
                if name and name not in selected:
                    selected.append(name)
        if book_number == 5:
            reveal_chapter = BOOK_BLUEPRINTS[4]["anchors"][5]
            if chapter_number < 5:
                selected = [name for name in selected if name != "Aris Thaxia"]
            elif chapter_number < 14 and story_code != "JAX-R012":
                selected = [name for name in selected if name != "Aris Thaxia"]
            if chapter_number >= 14:
                selected = [name for name in selected if name != "Unnamed Failed-Extraction Woman (name TBD)"]
                if "Aris Thaxia" not in selected:
                    selected.append("Aris Thaxia")
        ids: list[str] = []
        for name in selected:
            if name == "PALISADE" and book_number < 7:
                continue
            record = self.character_by_name[name]
            ids.append(record["internal_id"])
        return tuple(dict.fromkeys(ids))

    def _location(self, blueprint: dict, chapter_number: int, story_code: str | None) -> tuple[str, str]:
        overrides = {
            "JAX-E009": "Lovelace Orbital Transfer Ring", "JAX-R017": "Kestrel Reach Habitat",
            "JAX-R018": "Far Lantern — shipboard operational environment",
            "JAX-R019": "Far Lantern — shipboard operational environment",
            "JAX-E010": "Vespera Civic Continuity Forum", "JAX-R020": "Vespera Civic Continuity Forum",
            "JAX-R021": "Vespera Civic Continuity Forum", "JAX-R022": "Far Lantern — shipboard operational environment",
            "JAX-E011": "Interplanetary Cognition Tribunal Forum",
            "JAX-R023": "Interplanetary Cognition Tribunal Forum",
            "JAX-R024": "Interplanetary Cognition Tribunal Forum",
            "JAX-R025": "Far Lantern — shipboard operational environment",
            "JAX-R026": "Array Contact Isolation Lab", "JAX-R027": "Array Contact Isolation Lab",
            "JAX-R028": "Array Contact Isolation Lab", "JAX-R029": "Array Contact Isolation Lab",
            "JAX-R030": "Array Contact Isolation Lab", "JAX-E012": "Interplanetary Cognition Tribunal Forum",
            "JAX-R031": "Interplanetary Cognition Tribunal Forum",
            "JAX-R032": "Vespera Civic Continuity Forum",
            "JAX-R033": "Interplanetary Cognition Tribunal Forum",
            "JAX-R034": "Far Lantern — shipboard operational environment",
            "JAX-R035": "Far Lantern — shipboard operational environment",
        }
        name = overrides.get(story_code) or blueprint["locations"][(chapter_number - 1) // 15 % len(blueprint["locations"])]
        record = self.location_by_name[name]
        return record["internal_id"], name

    def _next_reveal(self, blueprint: dict, chapter_number: int) -> str | None:
        future = [
            code for position, code in sorted(blueprint["anchors"].items())
            if position > chapter_number and code.startswith("JAX-R")
        ]
        return future[0] if future else None

    def _restrictions(self, book_number: int, story_code: str | None, next_reveal: str | None) -> tuple[str, ...]:
        restrictions = [
            "Treat memory as evidence requiring corroboration, not as guaranteed objective truth.",
            "Keep neural access bounded by infrastructure, consent, latency, risk, and the configured technology limits.",
            "Do not resolve Zero Jack's exact ontology unless the selected reveal explicitly authorizes that fact.",
        ]
        if next_reveal:
            restrictions.append(f"Do not disclose {next_reveal} or any later protected reveal in this chapter.")
        if story_code:
            event = self.events[story_code]
            must_not = self._compact_sentence(event.get("must_not_change", ""))
            if must_not:
                restrictions.append(must_not)
            constraints = event.get("continuity_constraints", "")
            for line in constraints.splitlines():
                cleaned = line.strip().lstrip("- ").strip()
                if cleaned and cleaned not in restrictions:
                    restrictions.append(cleaned)
                if len(restrictions) >= 7:
                    break
        if book_number < 7:
            restrictions = [item for item in restrictions if "PALISADE" not in item]
        if book_number >= 6:
            restrictions.append("A local machine interface or branch is never automatically the whole distributed intelligence.")
            restrictions.append("Respect light-speed delay, ship logistics, energy, heat, custody, and jurisdiction limits.")
        return tuple(restrictions)

    def build_books(self) -> list[BookPlan]:
        books: list[BookPlan] = []
        for book_number, blueprint in enumerate(BOOK_BLUEPRINTS, start=1):
            chapters: list[ChapterPlan] = []
            for chapter_number in range(1, 46):
                story_code = blueprint["anchors"].get(chapter_number)
                next_reveal = self._next_reveal(blueprint, chapter_number)
                location_id, location_name = self._location(blueprint, chapter_number, story_code)
                characters = self._character_ids(blueprint["cast"], book_number, chapter_number, story_code)
                character_names = [self.character_names[item] for item in characters]
                if story_code:
                    event = self.events[story_code]
                    authority = "Protected canon reveal" if story_code.startswith("JAX-R") else "Canon-established event"
                    title = ANCHOR_TITLES[story_code]
                    objective = self._compact_sentence(event["event_summary"])
                    kickoff = (
                        f'Open with "{title}" as an immediate scene in {location_name}. '
                        f"Dramatize this bounded objective: {objective} End with a concrete consequence rather than an explanatory summary."
                    )
                    role = "Reveal" if story_code.startswith("JAX-R") else "Canon Anchor"
                    event_board = (
                        f"Role = {role}. Placement = {self._phase(chapter_number)}. "
                        f"Relationship = {event.get('date_or_sequence', 'Follow the prior accepted chapter')}. "
                        "Beat objective = the Optional chapter objective above."
                    )
                    story_control = (
                        f"Select only {story_code}. Its protected facts become usable only after this chapter is accepted."
                        if story_code.startswith("JAX-R")
                        else f"Leave protected-reveal controls unchecked. {story_code} is an assigned canon event, not permission to open a later reveal."
                    )
                else:
                    authority = "Proposed connective chapter"
                    title = f"{blueprint['motif']}: {CHAPTER_BEATS[chapter_number - 1]}"
                    pressure = MISSION_PRESSURES[(chapter_number + book_number - 2) % len(MISSION_PRESSURES)]
                    next_clause = f" Preserve the boundary around {next_reveal}." if next_reveal else " Preserve every unresolved adjacent question."
                    objective = (
                        f"Use a proposed {pressure} pressure test to force Jax and the selected participants to confront "
                        f"{blueprint['question']}. Change the investigation, relationship, custody, or available choice without "
                        f"creating a new canon outcome.{next_clause}"
                    )
                    kickoff = (
                        f'Open with "{title}" as an immediate scene in {location_name}. Put {character_names[0]} into a concrete '
                        f"action, interruption, or decision before explaining the investigation. Make the chapter's new evidence "
                        "change the next choice rather than repeat an earlier conclusion."
                    )
                    event_board = (
                        "Leave Chapter Event Sequence empty. This connective beat derives from the approved Book Plan, selected Canon, "
                        "objective, restrictions, and accepted prior continuity; it does not create a canon event by itself."
                    )
                    story_control = (
                        f"Leave all Story Control checkboxes empty. The next eligible protected reveal is {next_reveal}."
                        if next_reveal else "Leave all Story Control checkboxes empty unless the author deliberately amends the plan."
                    )
                pov_name = "Aris Thaxia" if book_number >= 6 and chapter_number in {9, 18, 27, 36} else character_names[0]
                chapters.append(
                    ChapterPlan(
                        number=chapter_number,
                        title=title,
                        authority=authority,
                        character_ids=characters,
                        characters=tuple(character_names),
                        location_id=location_id,
                        location_name=location_name,
                        pov_character=pov_name,
                        kickoff=kickoff,
                        objective=objective,
                        story_code=story_code,
                        event_board=event_board,
                        story_control=story_control,
                        restrictions=self._restrictions(book_number, story_code, next_reveal),
                    )
                )
            books.append(
                BookPlan(
                    number=book_number,
                    title=blueprint["title"],
                    motif=blueprint["motif"],
                    question=blueprint["question"],
                    arc=blueprint["arc"],
                    chapters=tuple(chapters),
                )
            )
        return books

    @staticmethod
    def _inline(value: str) -> str:
        value = html.escape(value.strip())
        value = re.sub(r"`([^`]+)`", r"<code>\1</code>", value)
        value = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", value)
        return value

    @classmethod
    def _fragment(cls, source: str) -> str:
        output: list[str] = []
        code: list[str] = []
        paragraph: list[str] = []
        in_code = False
        for line in source.splitlines():
            if line.startswith("```"):
                if paragraph:
                    output.append(f"<p>{cls._inline(' '.join(paragraph))}</p>")
                    paragraph.clear()
                if in_code:
                    output.append(f'<pre class="copy-block">{html.escape(chr(10).join(code))}</pre>')
                    code.clear()
                in_code = not in_code
                continue
            if in_code:
                code.append(line)
            elif not line.strip():
                if paragraph:
                    output.append(f"<p>{cls._inline(' '.join(paragraph))}</p>")
                    paragraph.clear()
            elif not line.startswith("<a ") and not line.startswith("### Chapter"):
                paragraph.append(line)
        if paragraph:
            output.append(f"<p>{cls._inline(' '.join(paragraph))}</p>")
        return "\n".join(output)

    def render_html(self, books: list[BookPlan]) -> str:
        toc: list[str] = []
        body: list[str] = []
        for book in books:
            links = "".join(
                f'<li><a href="#book-{book.number:02d}-chapter-{chapter.number:02d}">{chapter.number:02d}. {html.escape(chapter.title)}</a></li>'
                for chapter in book.chapters
            )
            toc.append(f'<section class="toc-book" id="book-{book.number:02d}-toc"><h2><a href="#book-{book.number:02d}">Book {book.number} · {html.escape(book.title)}</a></h2><ol>{links}</ol></section>')
            body.append(
                f'<section class="book" id="book-{book.number:02d}"><header class="book-title"><span>Book {book.number}</span>'
                f'<h1>{html.escape(book.title)}</h1></header><section class="book-planner"><h2>Book Planner</h2>'
                f'<p><strong>Primary question.</strong> {html.escape(book.question)}.</p>'
                f'<p><strong>Primary arc.</strong> {html.escape(book.arc)}</p>'
                '<p><strong>Status.</strong> Proposed planning blueprint derived from Master Canon. Approve Book Scope and Book Plan in Italus before using these chapter entries.</p>'
                f'</section><section class="book-chapter-index"><h2>Chapter navigation</h2><ol>{links}</ol></section></section>'
            )
            for chapter in book.chapters:
                body.append(
                    f'<article class="chapter" id="book-{book.number:02d}-chapter-{chapter.number:02d}">'
                    f'<nav><a href="#book-{book.number:02d}-toc">Return to TOC · Book {book.number}</a></nav>'
                    f'<div class="chapter-number">Book {book.number} · Chapter {chapter.number:02d}</div>'
                    f'<h2>{html.escape(chapter.title)}</h2>{self._fragment(chapter.as_text())}</article>'
                )
        css = """
@page { size: Letter; margin: .55in .62in .62in; }
* { box-sizing: border-box; }
:root { --sci-fi-navy: #010611; --sci-fi-panel: #071830; --sci-fi-link: #00566b; --sci-fi-violet: #5d46a8; --sci-fi-paper: #eef4f7; --sci-fi-ink: #102536; }
html { background: var(--sci-fi-navy); color: #dcefff; }
body { background: var(--sci-fi-paper); margin: 0; font: 10.1pt/1.4 Georgia, 'Times New Roman', serif; }
a { color: var(--sci-fi-link); text-decoration: none; font-weight: 700; }
code { color: #00485b; font: 8.4pt Consolas, monospace; overflow-wrap: anywhere; font-weight: 700; }
.cover { min-height: 9.6in; display:flex; flex-direction:column; justify-content:center; text-align:center; padding:.65in; background:linear-gradient(145deg,var(--sci-fi-navy),var(--sci-fi-panel) 58%,#24194d); color:#edf8ff; page-break-after:always; border:1px solid #2b7f99; }
.cover .eyebrow,.book-title span { text-transform:uppercase; letter-spacing:.17em; color:#77c8dd; font:700 9pt Arial,sans-serif; }
.cover h1 { font-size:36pt; line-height:1.02; margin:.2in 0; } .cover p { font-size:14pt; }
.contents { color:var(--sci-fi-ink); background:var(--sci-fi-paper); padding:.16in; page-break-after:always; }
.contents>h1 { color:#061a33; border-bottom:3px solid var(--sci-fi-violet); }
.toc-book { break-inside:avoid; margin-bottom:.18in; } .toc-book h2 { font-size:14pt; margin:0 0 .04in; }
.toc-book ol,.book-chapter-index ol { columns:2; column-gap:.28in; padding-left:.28in; margin:0; }
.toc-book li,.book-chapter-index li { break-inside:avoid; margin-bottom:.02in; }
.book { page-break-before:always; color:var(--sci-fi-ink); background:var(--sci-fi-paper); }
.book-title { background:linear-gradient(135deg,var(--sci-fi-panel),#22194b); color:#edf8ff; padding:.28in; border-bottom:4px solid #2b7f99; }
.book-title h1 { margin:.04in 0 0; font-size:25pt; }
.book-planner,.book-chapter-index { border:1px solid #7899aa; background:#f8fbfd; border-radius:8px; padding:.18in; margin:.2in 0; box-shadow:inset 4px 0 0 #5d46a8; }
.chapter { page-break-before:always; color:var(--sci-fi-ink); background:var(--sci-fi-paper); padding:.10in .03in .03in; }
.chapter nav { text-align:right; font:8.5pt Arial,sans-serif; }
.chapter-number { display:block; color:var(--sci-fi-link); margin:0 0 .10in; text-transform:uppercase; letter-spacing:.17em; font:700 9pt Arial,sans-serif; }
.chapter h2 { color:#061a33; font-size:22pt; margin:0 0 .2in; padding-bottom:.08in; border-bottom:3px double var(--sci-fi-violet); }
.chapter p { margin:0 0 .12in; } .chapter strong { color:#263a70; }
.copy-block { white-space:pre-wrap; font:9.1pt/1.42 Consolas,'Courier New',monospace; background:#e2edf3; color:#0d2738; border:1px solid #7899aa; border-left:5px solid var(--sci-fi-violet); padding:.12in; margin:.07in 0 .16in; break-inside:avoid; }
"""
        return (
            '<!doctype html><html><head><meta charset="utf-8"><title>The Jax Saga Complete Planning Guide</title>'
            f'<style>{css}</style></head><body><section class="cover"><div class="eyebrow">Italus Narrative Studio</div>'
            '<h1>The Jax Saga<br>Complete Planning Guide</h1><p>10 books · 450 proposed chapter-planning entries</p>'
            '<p>Master-Canon-aligned edition · 11 December 2026</p></section>'
            '<section class="contents" id="series-contents"><h1>Series contents</h1>' + ''.join(toc) + '</section>'
            + ''.join(body) + '</body></html>'
        )

    def write_markdown(self, books: list[BookPlan], output_dir: Path) -> None:
        output_dir.mkdir(parents=True, exist_ok=True)
        start = [
            "# The Jax Saga — Complete Planning Guide",
            "",
            "> Proposed planning blueprint derived from the completed Jax Master Canon. It does not modify or approve the live Italus project.",
            "",
            "## Series structure",
            "",
            "- 10 books.", "- 45 chapters per book.", "- Target chapter length: 4,000 words.",
            "- Books 1–5: What is consciousness?", "- Books 6–10: What is choice?", "",
            "## Book navigation", "",
        ]
        start.extend(f"- [Book {book.number} · {book.title}](Book-{book.number:02d}.md)" for book in books)
        (output_dir / "00-Start-here.md").write_text("\n".join(start) + "\n", encoding="utf-8")
        for book in books:
            nav = "\n".join(f"- [Chapter {c.number:02d} · {c.title}](#chapter-{c.number:02d})" for c in book.chapters)
            chapters = "\n\n".join(c.as_text().rstrip() for c in book.chapters)
            content = f"""# Book {book.number} · {book.title}

[Series guide](00-Start-here.md)

## Book Planner

**Planning status.** Proposed blueprint derived from Master Canon. Approve Book Scope and Book Plan in Italus before using the chapter entries.

**Primary question.** {book.question}.

**Primary arc.** {book.arc}

**Book restriction.** Preserve the authorized JAX reveal order, technology limits, evidence provenance, consent boundaries, and machine-scale limits. Proposed connective chapters do not become Master Canon until accepted prose advances continuity.

## Chapter navigation

{nav}

## Chapter Planner

{chapters}
"""
            (output_dir / f"Book-{book.number:02d}.md").write_text(content, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    builder = JaxGuideBuilder(args.project)
    books = builder.build_books()
    builder.write_markdown(books, args.output / "source")
    (args.output / "Jax-Saga-Complete-Planning-Guide.html").write_text(builder.render_html(books), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
