"""Workspace Book Ledger API and edition-bound publisher reports."""
import html
import io
import json
import os
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from difflib import SequenceMatcher
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from app.projects import project_loader
from app.services import book_ledger_service as ledger

router = APIRouter(prefix="/api/project/{project_id}/book-ledger", tags=["Book Ledger"])
POLICIES = {
    "General": "", "KDP": "https://kdp.amazon.com/en_US/help/topic/G200672390",
    "Wiley Books": "https://www.wiley.com/publishing/book/ai-guidelines",
    "IngramSpark": "https://www.ingramspark.com/blog/ingramsparks-catalog-integrity-announcement",
    "Draft2Digital": "https://draft2digital.com/content-guidelines/",
}
CHAPTER_DECORATOR_GLYPHS = {
    "classic_flourish": "───── ✦ ─────",
    "botanical": "───── ❦ ─────",
    "celestial": "─── ✧ ✦ ✧ ───",
    "ornamental_diamond": "─── ◇ ◆ ◇ ───",
}


def book(project_id, number, chapter):
    try:
        return ledger.read_book(project_id, number, chapter)
    except project_loader.ProjectNotFoundError as error:
        raise HTTPException(404, "Project not found.") from error
    except (ValueError, RuntimeError, KeyError, OSError) as error:
        raise HTTPException(409, "The Book Ledger could not verify the project records. " + str(error)) from error


@router.get("")
def get_book(project_id: str, number: int = Query(1, ge=1), chapter: int = Query(0, ge=0)):
    return {**book(project_id, number, chapter), "report_schema": "disclosure-v4"}


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    number: int = Field(ge=1)
    chapter: int = Field(default=0, ge=0)
    recipient: str = Field(max_length=60)
    versions: dict[str, str]
    declaration: str = Field(default="", max_length=16000)
    reviewer: str = Field(default="", max_length=160)
    images: str = Field(default="Unconfirmed", max_length=40)
    translations: str = Field(default="Unconfirmed", max_length=40)
    private_history: bool = False
    chapter_titles: dict[int, str] = Field(default_factory=dict)


class OriginDeclaration(BaseModel):
    number: int = Field(ge=1)
    chapter: int = Field(ge=1)
    generation: str = Field(max_length=80)
    version: str = Field(max_length=128)
    sha: str = Field(max_length=64)
    source: str = Field(max_length=20)
    reviewer: str = Field(min_length=1, max_length=160)
    note: str = Field(min_length=1, max_length=2000)


@router.post("/sources")
def declare_source(project_id: str, req: OriginDeclaration):
    if req.source not in ("author", "external", "provider", "unattributed") or not req.note.strip() or not req.reviewer.strip():
        raise HTTPException(422, "Provide the source, your name, and a source note.")
    data = book(project_id, req.number, req.chapter)
    if not any(d["id"] == req.generation and any(e.get("declarable") and e["version"] == req.version and e["sha"] == req.sha
               for e in d["events"]) for d in data["drafts"]):
        raise HTTPException(409, "This version has no verified additions to declare.")
    record = dict(req.model_dump() if hasattr(req,"model_dump") else req.dict())
    record.update(project=project_id, created=datetime.now(timezone.utc).isoformat())
    key = write_snapshot(project_loader.project_dir(project_id) / "author_ledger_sources", record)
    return {"key": key}


_EDIT_TOKEN = re.compile(ledger.WORD.pattern + r"|[\s\S]", re.UNICODE)


def edit_ranges(before, after):
    """Anchor matched words the same way as the Ledger, then compare gaps including punctuation."""
    texts = (before, after)
    words = [list(ledger.WORD.finditer(text)) for text in texts]
    anchors = SequenceMatcher(None, *([m.group() for m in side] for side in words), autojunk=False)
    changes = [[], []]
    previous = [0, 0]
    for left, right, size in anchors.get_matching_blocks():
        # The final empty matching block also visits the gap after the last word.
        for step in range(size or 1):
            starts = ([words[0][left+step].start(), words[1][right+step].start()]
                      if size else [len(before), len(after)])
            if before[previous[0]:starts[0]] != after[previous[1]:starts[1]]:
                tokens = [list(_EDIT_TOKEN.finditer(text, begin, end))
                          for text, begin, end in zip(texts, previous, starts)]
                gap = SequenceMatcher(None, *([m.group() for m in side] for side in tokens), autojunk=False)
                for kind, a, b, c, d in gap.get_opcodes():
                    if kind == "equal":
                        continue
                    for side, (start, stop) in enumerate(((a, b), (c, d))):
                        if start < stop:
                            changes[side].append((tokens[side][start].start(), tokens[side][stop-1].end()))
            if size:
                previous = [words[0][left+step].end(), words[1][right+step].end()]
    return changes


def revision_runs(text, mark):
    offset = 0
    for start, end in mark.get("ranges", ()):
        if offset < start:
            yield "", text[offset:start]
        yield mark["mode"], text[start:end]
        offset = end
    if offset < len(text) or not text:
        yield "", text[offset:]


def report_rows(data, request, highlights=None):
    if request.recipient not in POLICIES:
        raise HTTPException(422, "Choose a supported reporting profile.")
    allowed = ("Unconfirmed", "AI-generated", "No AI-generated material", "None included")
    if request.images not in allowed or request.translations not in allowed:
        raise HTTPException(422, "Unsupported asset declaration.")
    chosen = [d for d in data["drafts"] if d["id"] in request.versions]
    if not chosen or len(chosen) != len(request.versions) or any(request.versions[d["id"]] != d["version"] for d in chosen):
        raise HTTPException(409, "The selected drafts changed. Reopen the Ledger and review their versions.")
    if len({d["chapter"] for d in chosen}) != len(chosen):
        raise HTTPException(422, "Select one manuscript version per chapter.")
    complete = len(chosen) == (1 if request.chapter else data["chapters"]) and all(d["state"] == "Approved Continuity" for d in chosen)
    if any(len(t) > 200 or ch not in {d["chapter"] for d in chosen}
           for ch, t in request.chapter_titles.items()):
        raise HTTPException(422, "Enter a chapter title of up to 200 characters for a selected chapter.")
    kind = "Private development history" if request.private_history else "Manuscript development disclosure"
    name = data["book_title"] or f"{data['name']} — Book {data['number']}"
    scope_chapter_title = data.get("chapter_titles", {}).get(request.chapter, "") if request.chapter else ""
    scope = f"Book {data['number']}  ·  " + (
        (f"Chapter {request.chapter}" + (f"  ·  {scope_chapter_title}" if scope_chapter_title else ""))
        if request.chapter else f"{len(chosen)} of {data['chapters']} chapters")
    rows = [("label", kind), ("title", name),
            ("meta", scope + "  ·  " + ("Approved manuscript" if complete else "Working manuscript"))]
    if request.reviewer.strip():
        rows.append(("meta", "Prepared by " + request.reviewer.strip()))
    if request.recipient != "General":
        rows.append(("meta", "Prepared for " + request.recipient))
    if not request.private_history:
        rows.append(("meta", "This disclosure covers the selected chapter versions and the work recorded in Italus. The author supplies the declaration below."))
    for d in chosen:
        origin = d["origin"]
        total = sum(origin.values())
        ch = d["chapter"]
        title = data.get("chapter_titles", {}).get(ch) or request.chapter_titles.get(ch, "").strip()
        decorator = CHAPTER_DECORATOR_GLYPHS.get(data.get("chapter_decorators", {}).get(ch, ""), "")
        heading = f"CHAPTER {ch}"
        if title:
            heading += (f"\n{decorator}" if decorator else "") + f"\n{title}"
        rows.append(("chapter_heading", heading))
        if request.private_history:
            planning_rows = [
                item for item in data.get("planning_history") or []
                if int(item.get("chapter_number") or 0) == ch
            ]
            if planning_rows:
                rows.append(("label", "Chapter planning and continuity"))
            for item in planning_rows:
                when = item.get("recorded_at") or "Date unavailable"
                if item.get("event_type") == "chapter_plan_saved":
                    recommendation = item.get("recommendation") or {}
                    selection = item.get("author_selection") or {}
                    rows.append(("meta", when + " · Chapter Plan saved"))
                    if recommendation.get("recommended_development_type"):
                        rows.append(("text", "Italus recommendation · " + str(
                            recommendation["recommended_development_type"]
                        ) + " · " + str(recommendation.get("reason") or "")))
                    rows.append(("text", "Author-selected chapter development · " + str(
                        selection.get("development_type") or "Not selected"
                    )))
                    if item.get("changes"):
                        rows.append(("text", "Changed · " + " · ".join(
                            str(value) for value in item["changes"]
                        )))
                    direction = item.get("direction") or {}
                    for label, key in (
                        ("Starting state", "starting_state"),
                        ("Required advancement", "progression_obligation"),
                        ("Ending condition", "ending_condition"),
                    ):
                        if direction.get(key):
                            rows.append(("text", label + " · " + str(direction[key])))
                    for beat in item.get("beats") or []:
                        rows.append(("text", "Optional beat · " + str(
                            beat.get("title") or "Untitled beat"
                        ) + " · " + str(beat.get("instruction") or "") + (
                            " · Author approved" if beat.get("approved") else " · Not approved"
                        ) + (
                            " · Enabled" if beat.get("enabled") else " · Disabled"
                        )))
                elif item.get("event_type") == "approved_continuity_committed":
                    rows.append(("meta", when + " · Approved Continuity recorded"))
                    refresh = item.get("downstream_refresh") or {}
                    rows.append(("text", "Downstream Chapter Knowledge · " + str(
                        refresh.get("status") or "No refresh required"
                    ).replace("_", " ")))
        history = []
        for other in data["drafts"]:
            if other["chapter"] == ch:
                outcome = other["state"]
                if other["id"] == d["id"]:
                    outcome += " (selected for this report)"
                history.append((other["created"], other["model"], outcome))
        for attempt in data["attempts"]:
            if attempt["chapter"] == ch:
                outcome = attempt["explanation"]
                history.append((attempt["time"], attempt["model"], outcome))
        rows.append(("label", "Generation history"))
        dated_rows = []
        for timestamp, model, outcome in history:
            when = datetime.fromisoformat(timestamp.replace("Z", "+00:00")).astimezone(timezone.utc) if timestamp else None
            label = when.strftime("%d %b %Y, %H:%M UTC") if when else "Date unavailable"
            dated_rows.append((when, " · ".join(filter(None, (label, model, outcome)))))
        for _, description in sorted(dated_rows, key=lambda row: (row[0] is None, row[0], row[1])):
            rows.append(("meta", description))
        rows.append(("label", "Selected manuscript version"))
        provider = {"anthropic":"Anthropic", "openai":"OpenAI"}.get(d["provider"], d["provider"])
        model_name = d["model"]
        simple_claude = re.fullmatch(r"claude-(sonnet|opus|haiku)-(\d+)", model_name)
        if simple_claude:
            model_name = f"Claude {simple_claude[1].title()} {simple_claude[2]}"
        rows.append(("text", f"The initial prose was AI-generated. {model_name} ({provider}) drafted the chapter and revised it in a second editorial pass."))
        author_edits = [e for e in d["events"] if e.get("operation") == "AUTHOR_EDIT"]
        edits = [e for e in author_edits if e.get("diff")]
        if edits:
            added = sum(e["diff"]["added"] for e in edits)
            removed = sum(e["diff"]["removed"] for e in edits)
            rows.append(("text", f"Across {len(edits)} recorded text revision{'s' if len(edits) != 1 else ''} with comparable versions, the saved edits added {added:,} words and removed {removed:,}. A word revised more than once can count in several edits."))
        if any(e.get("notice") == "Earlier version unavailable for comparison." for e in d["events"]):
            rows.append(("meta", "An earlier version is unavailable. Revision totals cover only changes with a recorded comparison."))
        checks = [e for e in d["events"] if e["title"] in
                  {"Local revalidation", "Saved revision and revalidated", "Revalidated saved draft"} or e.get("executions") is not None]
        if checks:
            models = sorted({e["model"] for e in checks if e.get("model") and e.get("receipt")})
            families = sorted({"Gemma" if m.startswith("gemma") else "Qwen" if m.startswith("qwen") else m for m in models})
            detail = " with " + " and ".join(families) if families else ""
            rows.append(("text", "Italus reviewed saved passages" + detail + " for consistency with the chapter plan and writing rules. These checks added zero words to the manuscript."))
        if any(e["title"] == "Escalated to provider" for e in d["events"]):
            rows.append(("text", "The external AI provider also reviewed saved prose for compliance. This review contributed zero manuscript words."))
        rows.extend([("label", "Wording in this version"), ("metric", f"{total:,} words")])
        names = {"provider": "AI-generated wording", "author": "Author-declared original wording",
                 "external": "Externally sourced wording", "unattributed": "Author Edited Text"}
        for origin_type, count in origin.items():
            if count:
                rows.append(("text", f"{names.get(origin_type, origin_type)}   ·   {count:,} words ({100 * count / total:.2f}%)"))
        if origin.get("unattributed"):
            rows.append(("meta", "Author Edited Text entered this manuscript version through saved author revisions. It may include wording written by the author or wording the author pasted from another source."))
        rows.append(("heading", "Author edits to the selected draft"))
        if edits and highlights is not None:
            rows.append(("meta", "Before marks removed wording. After marks added wording. A replacement appears in both passages."))
        if not author_edits:
            rows.append(("text", "The Ledger contains no saved author edits for this draft."))
        for index, event in enumerate(author_edits, 1):
            when = datetime.fromisoformat(event["time"].replace("Z", "+00:00")).astimezone(timezone.utc)
            rows.append(("label", f"Revision {index} · {when:%d %b %Y, %H:%M UTC}"))
            diff = event.get("diff")
            if not diff:
                message = ("An earlier version is unavailable for comparison." if event.get("notice")
                           else "The saved wording was unchanged.")
                rows.append(("meta", message))
                continue
            passages = diff["passages"]
            rows.append(("meta", f"{diff['added']:,} words added · {diff['removed']:,} words removed"))
            for position, passage in enumerate(passages, 1):
                ranges = edit_ranges(passage["before"], passage["after"]) if highlights is not None else ([], [])
                for (label, key, mode), spans in zip((("Before", "before", "del"), ("After", "after", "ins")), ranges):
                    wording = passage[key]
                    rows.append(("label", f"Passage {position} of {len(passages)} · {label}"))
                    if not wording:
                        rows.append(("meta", "No passage at this location."))
                    else:
                        if not wording.strip():
                            rows.append(("meta", "Whitespace only · " + ascii(wording)))
                        if spans:
                            highlights[str(len(rows))] = {"mode": mode, "ranges": spans}
                        rows.append(("excerpt", wording))
        if request.recipient == "Wiley Books":
            rows.append(("text", "Drafting and editorial model recorded for this chapter · " + d["model"]))
            check_models = sorted({e["model"] for e in d["events"] if e.get("model") and e.get("receipt")})
            if check_models:
                rows.append(("text", "Models identified on validation receipts · " + ", ".join(check_models)))
        if request.private_history:
            rows.append(("meta", f"Generation {d['id']} · Version {d['version']} · SHA-256 {d['sha']}"))
            for e in d["events"]:
                rows.append(("heading", e["time"] + " · " + e["title"]))
                for k in ("version", "sha", "receipt", "model", "outcome", "note", "rule", "executions", "reused_batches"):
                    if k in e:
                        rows.append(("text", k.replace("_"," ").title() + " · " + str(e[k])))
                authority = e.get("planning_authority") or {}
                if authority.get("chapter_direction_authority_sha256"):
                    rows.append(("text", "Chapter Direction sent to the provider · SHA-256 " + str(
                        authority["chapter_direction_authority_sha256"]
                    )))
                if authority.get("validator_sidecar_sha256"):
                    rows.append(("text", "Validation authority snapshot · SHA-256 " + str(
                        authority["validator_sidecar_sha256"]
                    )))
                if e.get("origin"):
                    rows.append(("text", "Wording in this version · " + ", ".join(f"{n:,} {k}" for k,n in e["origin"].items())))
                if e.get("declaration"):
                    dec = e["declaration"]
                    rows.append(("text", f"Source declared by {dec['reviewer']} · {dec['source']} · {dec['note']}"))
                for p in e.get("passes", []) + e.get("batches", []):
                    rows.append(("text", " · ".join(str(v) for v in p.values())))
                if e.get("operation") != "AUTHOR_EDIT":
                    for change in e.get("diff", {}).get("passages", []):
                        rows.extend([("text", "Before · " + change["before"]), ("text", "After · " + change["after"])])
                for card in e.get("cards", []):
                    rows.append(("text", f"{card['rule_id']} · {card['verdict']} · {card.get('rationale','')}"))
    if request.recipient == "KDP":
        rows.append(("heading", "AI-generated content"))
        rows.append(("text", "Text · Selected chapters descend from provider-generated drafts."))
        rows.extend([("text", "Images · " + request.images), ("text", "Translations · " + request.translations)])
    if request.recipient == "IngramSpark":
        rows.append(("text", "IngramSpark lists automated and AI-generated content among the grounds for catalog removal. IngramSpark determines distribution eligibility."))
    if request.recipient == "Draft2Digital":
        rows.append(("text", "Draft2Digital requires extensive human editing for wholly AI-generated content. Recorded revision counts alone cannot establish whether that standard is met."))
    if POLICIES[request.recipient]:
        rows.append(("text", "Recipient guidance · " + POLICIES[request.recipient]))
    rows.extend([("heading", "Author declaration"), ("text", request.declaration.strip() or "Author declaration pending.")])
    return rows


def report_dir(project_id):
    project_loader.load_manifest(project_id)
    return project_loader.project_dir(project_id) / "author_ledger_reports"


@router.post("/reports")
def freeze_report(project_id: str, request: ReportRequest):
    data = book(project_id, request.number, request.chapter)
    highlights = {}
    rows = report_rows(data, request, highlights)
    stamp = datetime.now(timezone.utc).isoformat()
    rows.append(("meta", "Prepared " + datetime.fromisoformat(stamp).strftime("%d %B %Y at %H:%M UTC")))
    record = {"id": uuid4().hex, "project": project_id, "number": request.number, "chapter": request.chapter,
              "recipient": request.recipient, "private_history": request.private_history, "versions": request.versions,
              "created": stamp, "rows": rows, "report_schema": "disclosure-v4", "word_highlights": highlights,
              "manuscript_evidence": [{"chapter": d["chapter"], "generation": d["id"], "version": d["version"],
                                       "sha256": d["sha"]} for d in data["drafts"] if d["id"] in request.versions]}
    key = write_snapshot(report_dir(project_id), record)
    return {"key": key, "created": stamp, "rows": rows}


def write_snapshot(directory, record):
    raw = json.dumps(record, ensure_ascii=False, sort_keys=True).encode("utf-8")
    key = sha256(raw).hexdigest()
    directory.mkdir(parents=True, exist_ok=True)
    tmp = directory / (uuid4().hex + ".tmp")
    try:
        tmp.write_bytes(raw)
        tmp.replace(directory / (key + ".json"))
    finally:
        tmp.unlink(missing_ok=True)
    return key


@router.get("/reports")
def list_reports(project_id: str, number: int = Query(ge=1)):
    reports = []
    for f in report_dir(project_id).glob("*.json"):
        try:
            record = frozen(project_id, f.stem)
        except HTTPException as error:
            if error.status_code == 404:
                continue  # Another workspace removed this report while listing.
            raise
        if record["number"] == number:
            reports.append({**ledger.selected(record, "created recipient chapter private_history"), "key": f.stem})
    return sorted(reports, key=lambda r: r["created"], reverse=True)


def frozen(project_id, key):
    return read_snapshot(report_dir(project_id), key)


def read_snapshot(directory, key):
    if not re.fullmatch("[a-f0-9]{64}", key):
        raise HTTPException(404, "Unknown report.")
    path = directory / (key + ".json")
    try:
        raw = path.read_bytes()
    except FileNotFoundError as error:
        raise HTTPException(404, "This saved report is no longer available.") from error
    if sha256(raw).hexdigest() != key:
        raise HTTPException(409, "Frozen report integrity check failed.")
    return json.loads(raw)


@router.delete("/reports/{key}")
def delete_report(project_id: str, key: str):
    return remove_snapshot(report_dir(project_id), key)


def remove_snapshot(directory, key):
    if not re.fullmatch("[a-f0-9]{64}", key):
        raise HTTPException(404, "Unknown report.")
    try:
        (directory / (key + ".json")).unlink()
    except FileNotFoundError:
        pass  # Repeating a completed deletion has the same result.
    except OSError as error:
        raise HTTPException(409, "The saved report could not be deleted. Try again.") from error
    return {"key": key, "deleted": True}


def docx(rows, highlights=None):
    highlights = highlights or {}
    # Font sizes are half-points. Paragraph spacing uses twentieths of a point.
    styles = {
        "title": ("Title", "Georgia", 52, "151C20", 50, 110),
        "heading": ("Heading1", "Georgia", 32, "163E42", 220, 75),
        "label": ("Caption", "Calibri", 20, "67512A", 130, 45),
        "meta": ("Subtitle", "Calibri", 21, "4E5B61", 0, 65),
        "metric": ("LedgerMetric", "Georgia", 34, "163E42", 0, 70),
        "text": ("Normal", "Calibri", 23, "212A30", 0, 85),
        "excerpt": ("Quote", "Georgia", 22, "253B40", 0, 105),
        "chapter_heading": ("ChapterHeading", "Georgia", 34, "163E42", 240, 100),
    }
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    definitions = []
    for kind, (sid, font, size, color, before, after) in styles.items():
        keep = "<w:keepNext/>" if kind in ("title", "heading", "label") else ""
        indent = '<w:ind w:left="300"/>' if kind == "excerpt" else ""
        bold = "<w:b/>" if kind == "label" else ""
        definitions.append(f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{sid}"/>'
                           f'<w:pPr>{keep}<w:spacing w:before="{before}" w:after="{after}" w:line="265" w:lineRule="auto"/>{indent}</w:pPr>'
                           f'<w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}"/>{bold}<w:color w:val="{color}"/><w:sz w:val="{size}"/></w:rPr></w:style>')
    def paragraph(style, text, index):
        if style == "table":
            widths = (3450, 900, 2150, 2350)
            grid = "".join(f'<w:gridCol w:w="{width}"/>' for width in widths)
            table = ['<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/></w:tblPr><w:tblGrid>' + grid + '</w:tblGrid>']
            for n, cells in enumerate(text):
                table.append("<w:tr>" + ("<w:trPr><w:tblHeader/></w:trPr>" if n == 0 else ""))
                for i, cell in enumerate(cells):
                    width = widths[i]
                    shade = '<w:shd w:fill="E8EFF0"/>' if n in (0, len(text)-1) else ""
                    bold = "<w:b/>" if n in (0, len(text)-1) else ""
                    align = "right" if i else "left"
                    table.append(f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{shade}</w:tcPr>'
                                 f'<w:p><w:pPr><w:jc w:val="{align}"/></w:pPr><w:r><w:rPr>{bold}</w:rPr>'
                                 f'<w:t>{html.escape(cell)}</w:t></w:r></w:p></w:tc>')
                table.append("</w:tr>")
            return "".join(table) + "</w:tbl>"
        align = '<w:jc w:val="center"/>' if style == "chapter_heading" else ""
        start = f'<w:p><w:pPr><w:pStyle w:val="{styles[style][0]}"/>{align}</w:pPr>'
        parts = [start]
        props = {"": "", "del": '<w:rPr><w:strike/><w:shd w:val="clear" w:fill="FADCDD"/></w:rPr>',
                 "ins": '<w:rPr><w:u w:val="single"/><w:shd w:val="clear" w:fill="D9EFDF"/></w:rPr>'}
        for mode, wording in revision_runs(text, highlights.get(str(index), {})):
            clean = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", wording)
            for n, line in enumerate(clean.split("\n")):
                if n:
                    parts.extend(("</w:p>", start))
                parts.append(f'<w:r>{props[mode]}<w:t xml:space="preserve">{html.escape(line)}</w:t></w:r>')
        return "".join(parts) + "</w:p>"
    output = io.BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>')
        z.writestr("word/_rels/document.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="styles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr("word/styles.xml", f'<w:styles xmlns:w="{ns}">' + "".join(definitions) + '</w:styles>')
        z.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' + "".join(paragraph(k,v,i) for i,(k,v) in enumerate(rows)) + '<w:sectPr><w:pgMar w:top="1440" w:bottom="1440" w:left="1440" w:right="1440"/></w:sectPr></w:body></w:document>')
    return output.getvalue()


def pdf(rows, highlights=None):
    highlights = highlights or {}
    candidates = [Path(os.environ.get(var, "C:/Program Files")) / browser for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")
                  for browser in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")]
    browser = next((p for p in candidates if p.is_file()), None)
    if not browser:
        raise HTTPException(503, "Install Microsoft Edge or Chrome to render PDF reports on this server.")
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        document = work / "report.html"
        tags = {"title": "h1", "heading": "h2", "chapter_heading": "h2", "text": "p", "meta": "p", "metric": "p", "label": "p", "excerpt": "blockquote"}
        css = """@page{size:letter;margin:0.75in 0.9in}body{font:11.5pt/1.36 Calibri,Arial,sans-serif;color:#212a30}
        h1,h2,.metric{font-family:Georgia,serif;font-weight:normal}h1{font-size:29pt;margin:4pt 0 9pt}
        h2{font-size:17pt;color:#163e42;margin:16pt 0 6pt}p{margin:0 0 6pt}
        .chapter_heading{text-align:center;white-space:pre-line;letter-spacing:.02em;margin:20pt 0 10pt}
        .label{font-size:9pt;text-transform:uppercase;letter-spacing:1pt;font-weight:bold;color:#67512a;margin:12pt 0 4pt}
        .meta{font-size:10.5pt;color:#4e5b61}.metric{font-size:20pt;color:#163e42}.excerpt{margin:0 0 10pt 12pt;font-family:Georgia,serif}
        h1,h2,.label{break-after:avoid}body>*{white-space:pre-wrap;overflow-wrap:anywhere}p,blockquote{orphans:2;widows:2}"""
        css += "del,ins{print-color-adjust:exact;-webkit-print-color-adjust:exact}del{background:#fadcdd;text-decoration:line-through}ins{background:#d9efdf;text-decoration:underline}"
        blocks = []
        css += "table{width:100%;border-collapse:collapse;font-size:10.5pt}th,td{text-align:right;padding:5pt;border-bottom:1px solid #bacccd}th:first-child,td:first-child{text-align:left}th,tr:last-child td{font-weight:bold}tr{break-inside:avoid}"
        for index, (kind, value) in enumerate(rows):
            if kind == "table":
                table = ["<table>"]
                for n, cells in enumerate(value):
                    tag = "td" if n else "th"
                    if n == 0:
                        table.append("<thead>")
                    table.append("<tr>" + "".join(f"<{tag}>{html.escape(cell)}</{tag}>" for cell in cells) + "</tr>")
                    if n == 0:
                        table.append("</thead><tbody>")
                blocks.append("".join(table) + "</tbody></table>")
                continue
            parts = [f"<{mode}>{html.escape(s)}</{mode}>" if mode else html.escape(s)
                     for mode,s in revision_runs(value, highlights.get(str(index), {}))]
            blocks.append(f'<{tags[kind]} class="{kind}">{"".join(parts)}</{tags[kind]}>')
        document.write_text('<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><style>' + css + '</style>' + "".join(blocks), encoding="utf-8")
        target = work / "report.pdf"
        try:
            subprocess.run([str(browser), "--headless", "--disable-gpu", "--no-first-run", "--disable-background-networking",
                            "--user-data-dir=" + str(work / "profile"), "--no-pdf-header-footer", "--print-to-pdf=" + str(target), document.as_uri()],
                           cwd=tmp, timeout=90, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return target.read_bytes()
        except (subprocess.SubprocessError, OSError) as error:
            raise HTTPException(503, "PDF rendering failed. The frozen report is available for retry.") from error


@router.get("/reports/{key}/{fmt}")
def download_report(project_id: str, key: str, fmt: str):
    record = frozen(project_id, key)
    audience = "Private-History" if record["private_history"] else "Publisher-Disclosure"
    return render_download(record, fmt, f'Book-{record["number"]}-{audience}-{key[:10]}')


def render_download(record, fmt, filename):
    rows = record["rows"]
    highlights = record.get("word_highlights", {})
    if fmt == "docx":
        body, mime = docx(rows, highlights), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif fmt == "pdf":
        body, mime = pdf(rows, highlights), "application/pdf"
    elif fmt in ("md", "txt"):
        # Escape HTML and Markdown for user-authored disclosure and prose.
        def line(kind, value, index):
            if kind == "table":
                if fmt == "txt":
                    return "\n".join("\t".join(cells) for cells in value)
                lines = ["| " + " | ".join(line("text", cell, -1) for cell in cells) + " |" for cells in value]
                lines.insert(1, "| :--- | ---: | ---: | ---: |")
                return "\n".join(lines)
            mark = highlights.get(str(index))
            if mark:
                if fmt == "txt":
                    delimiters = {"del": ("[-", "-]"), "ins": ("{+", "+}"), "": ("", "")}
                    return "".join(delimiters[mode][0] + s + delimiters[mode][1] for mode,s in revision_runs(value, mark))
                # Escape all manuscript text; only the renderer supplies tags.
                inline = "".join(f"<{mode}>{html.escape(s)}</{mode}>" if mode else html.escape(s)
                                 for mode,s in revision_runs(value, mark))
                return '<blockquote><pre>' + inline + '</pre></blockquote>'
            if fmt == "txt":
                return value
            literal = re.sub(r"([\\\x60*_\[\]#!|>~+-])", r"\\\1", html.escape(value, quote=False))
            if kind == "excerpt":
                return "\n".join("> " + line for line in literal.splitlines())
            return {"text": "", "title": "# ", "heading": "## ", "chapter_heading": "## ", "meta": "", "metric": "", "label": "### "}[kind] + literal
        body = "\n\n".join(line(k,v,i) for i,(k,v) in enumerate(rows)) + "\n"
        mime = "text/markdown" if fmt == "md" else "text/plain"
    else:
        raise HTTPException(404, "Unknown format.")
    return Response(body, media_type=mime, headers={"Cache-Control":"no-store", "Content-Disposition": f'attachment; filename="{filename}.{fmt}"'})

