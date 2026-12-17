"""Read-only book development history projected from project-local evidence."""
from __future__ import annotations

import hashlib
import json
import re
import logging
from datetime import datetime, timezone
from uuid import uuid4
from collections import Counter, defaultdict
from decimal import Decimal
from difflib import SequenceMatcher

from app.projects import project_loader
from app.services import approved_continuity_service as continuity
from app.services import candidate_semantic_validation_store_service as semantic
from app.services import candidate_validation_resolution_service as resolutions
from app.services import provider_generation_receipt_service as generation
from app.services.ledger_outcome_service import OUTPUT_LIMITS, attempt_outcome, output_limit_message

WORD = re.compile(r"[^\W_]+(?:[’'-][^\W_]+)*", re.UNICODE)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def json_rows(path):
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def selected(row, keys):
    return {key: row[key] for key in keys.split() if key in row}


def capture_check(project_id, generation_id, operation, result):
    """Persist the route outcome, including checks which legitimately made zero calls."""
    local = result.get("local_semantic_validation") or {}
    replay = result.get("idempotent_replay") or local.get("idempotent_replay")
    record = {"generation": generation_id, "operation": operation, "time": datetime.now(timezone.utc).isoformat(),
              "version": result.get("current_version_id"), "write": result.get("review_write"),
              "status": local.get("status"), "reason": local.get("reason"), "replay": bool(replay),
              "receipt": local.get("semantic_validation_id")}
    # Keep the check tied to what the author actually saw, including deterministic cards.
    candidate = result.get("validation") or {}
    record["cards"] = [selected(card, "rule_id rule_type status evaluation_mode") for card in candidate.get("content_rules", [])]
    raw = json.dumps(record, ensure_ascii=False, sort_keys=True).encode()
    try:
        directory = project_loader.project_dir(project_id) / "author_ledger_checks"
        directory.mkdir(exist_ok=True)
        path = directory / (hashlib.sha256(raw).hexdigest() + ".json")
        tmp = directory / (uuid4().hex + ".tmp")
        try:
            tmp.write_bytes(raw)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    except OSError:
        logging.getLogger(__name__).exception("Could not record supplemental Book Ledger check")
        result["ledger_notice"] = "The check completed but its supplemental Ledger entry could not be saved."
    return result


def compare(before, after, previous_labels, added_label):
    # Match identical lines first. Only tokenize changed blocks for fine alignment.
    old_lines, new_lines = before.splitlines(keepends=True), after.splitlines(keepends=True)
    old_words = [WORD.findall(line) for line in old_lines]
    new_words = [WORD.findall(line) for line in new_lines]
    offsets = [0]
    for line in old_words:
        offsets.append(offsets[-1] + len(line))
    labels, passages = [], []
    added = removed = 0
    for tag, i, j, a, b in SequenceMatcher(None, old_lines, new_lines, autojunk=False).get_opcodes():
        prior = previous_labels[offsets[i]:offsets[j]]
        if tag == "equal":
            labels.extend(prior)
            continue
        passages.append({"line": a + 1, "before": "".join(old_lines[i:j]), "after": "".join(new_lines[a:b])})
        old = [w for line in old_words[i:j] for w in line]
        new = [w for line in new_words[a:b] for w in line]
        for kind, start, end, first, last in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
            if kind == "equal":
                labels.extend(prior[start:end])
            else:
                removed += end - start
                added += last - first
                labels.extend([added_label] * (last - first))
    return labels, {"added": added, "removed": removed, "passages": passages}


def read_book(project_id, number, chapter=0):
    manifest = project_loader.load_manifest(project_id)
    root = project_loader.project_dir(project_id)
    if not (1 <= number <= manifest.book_count and 0 <= chapter <= manifest.chapters_per_book):
        raise ValueError("Book or chapter is outside this project.")
    plan = project_loader.read_json(root / "book_plan.json", {})
    titles = {b["book_number"]: b.get("title") or "" for b in plan.get("books", [])}
    chapter_plan = project_loader.read_json(root / "chapter_plan.json", {})
    chapter_titles = {ch["chapter_number"]: ch.get("title") or ch.get("chapter_title") or ""
                      for b in chapter_plan.get("books", []) if b["book_number"] == number
                      for ch in b.get("chapters", [])}
    chapter_decorators = {ch["chapter_number"]: ch.get("chapter_decorator") or "none"
                          for b in chapter_plan.get("books", []) if b["book_number"] == number
                          for ch in b.get("chapters", [])}
    excluded = set()
    for path in (root / "ledger_baselines").glob("*.json"):
        baseline = project_loader.read_json(path)
        if baseline.get("project_id") == project_id:
            excluded.update(baseline.get("archived_development_generation_ids", []))
    continuity_document = continuity.read_approved_continuity_document(project_id)["document"]
    commits = {r["generation_id"]: r for r in continuity_document["commits"]}
    superseded_commits = {r["generation_id"]: r for r in continuity_document.get("superseded_commits", [])}
    reopenings_by_generation = defaultdict(list)
    for reopening in continuity_document.get("reopenings", []):
        reopenings_by_generation[str(reopening.get("generation_id") or "")].append(reopening)
    origin_by_gen = {}
    for path in (root / "provenance/origins").glob("origin_*.json"):
        row = project_loader.read_json(path)
        origin_by_gen[row["generation_id"]] = row
    events = defaultdict(list)
    for row in json_rows(root / "provenance/provenance_events.jsonl"):
        events[row["source_generation_id"]].append(row)
    resolution_rows = defaultdict(list)
    for row in json_rows(root / "provenance/candidate_validation_resolutions.jsonl"):
        resolutions.verify_record_integrity(row)
        resolution_rows[row["generation_id"]].append(row)
    usage = json_rows(root / "usage/provider_usage_events.jsonl")
    usage_by_gen = defaultdict(list)
    for row in usage:
        usage_by_gen[row.get("generation_id")].append(row)
    result = []
    warnings = []
    declarations = {}
    for file in (root / "author_ledger_sources").glob("*.json"):
        raw = file.read_text(encoding="utf-8")
        record = json.loads(raw)
        if digest(raw) != file.stem or record["project"] != project_id:
            raise ValueError("Source declaration failed its integrity check.")
        key = (record["generation"], record["version"], record["sha"])
        if key not in declarations or record["created"] > declarations[key]["created"]:
            declarations[key] = record
    by_generation = {}
    versions = {}
    texts = {}
    for path in sorted((root / "usage/provider_generation_receipts").glob("gen_*.json")):
        if path.stem in excluded:
            continue
        r = generation.get_receipt(project_id, path.stem)
        if r["book_number"] != number or (chapter and r["chapter_number"] != chapter):
            continue
        gid, text = r["generation_id"], r["output_text"]
        two = r.get("two_pass_execution") or {}
        if not all(two.get(k) for k in ("composition_pass", "editorial_pass")):
            warnings.append(f"{gid} has incomplete two-pass evidence and is outside completed production drafts.")
            continue
        sha = digest(text)
        if sha != r["output_text_sha256"]:
            raise ValueError("Generated prose failed its integrity check.")
        origin = origin_by_gen.get(gid, {})
        if origin and origin.get("content_hash") != sha:
            raise ValueError("Generation origin does not match its prose.")
        version = origin.get("version_id") or gid
        labels = ["provider"] * len(WORD.findall(text))
        versions[(gid, version)] = (sha, labels)
        texts[sha] = text
        passes = []
        for key, usage_key in (("composition_pass", "composition_usage_event"), ("editorial_pass", "usage_event")):
            info = two[key]
            charge = r.get(usage_key) or {}
            passes.append({**selected(info, "role received_at returned_model_id stop_reason"),
                           **selected(charge, "usage_event_id actual_cost currency actual_input_tokens actual_output_tokens")})
        kind = "Generated chapter"
        parent = r.get("repair_for_generation_id") or r.get("replacement_for_generation_id")
        if parent:
            kind = "Repaired draft" if r.get("repair_for_generation_id") else "Generated replacement draft"
        timeline = [{"title": kind, "time": r["recorded_at"], "version": version, "sha": sha,
                     "passes": passes, "parent": parent, "parent_archived": parent in excluded,
                     "model": r["model_id"], "origin": dict(Counter(labels))}]
        state = "Working draft"
        for event in events[gid]:
            next_text = event["content_after"]
            next_hash = digest(next_text)
            if next_hash != event["after_hash"]:
                raise ValueError("Saved prose failed its integrity check.")
            op = event["operation"]
            action = (event.get("metadata") or {}).get("review_action")
            title = {"AUTHOR_EDIT": "Saved and requested local revalidation" if action == "edit" else "Saved current text",
                     "AUTHOR_REJECT": "Rejected draft", "AUTHOR_ACCEPT": "Accepted draft",
                     "AUTHOR_REOPEN": "Reopened latest chapter for correction",
                     "AUTHOR_REOPEN_SCOPE_CHANGE": "Expanded correction scope to Chapter Plan and text"}.get(op, op.replace("_", " ").title())
            item = {"title": title, "operation": op, "time": event["timestamp"], "version": event["version_id"], "sha": next_hash}
            parents = event["parent_version_ids"]
            prior = versions.get((gid, parents[0])) if len(parents) == 1 else None
            if prior and prior[0] == event["before_hash"]:
                source = "provider" if op in ("MODEL_REWRITE", "MODEL_COPYEDIT") else "unattributed"
                declaration = declarations.get((gid, event["version_id"], next_hash))
                if op == "AUTHOR_EDIT" and declaration:
                    source = declaration["source"]
                    item["declaration"] = selected(declaration, "source reviewer note created")
                labels, diff = compare(texts[prior[0]], next_text, prior[1], source)
                if next_hash != prior[0]:
                    item.update(diff=diff, before_sha=prior[0], declarable=op == "AUTHOR_EDIT" and diff["added"] > 0)
            else:
                labels = ["unattributed"] * len(WORD.findall(next_text))
                item["notice"] = "Earlier version unavailable for comparison."
            sha, version = next_hash, event["version_id"]
            versions[(gid, version)] = (sha, labels)
            texts[sha] = next_text
            item["origin"] = dict(Counter(labels))
            timeline.append(item)
            if op in ("AUTHOR_ACCEPT", "AUTHOR_REJECT"):
                state = title
        commit = commits.get(gid)
        superseded_commit = superseded_commits.get(gid)
        if superseded_commit:
            timeline.append({"title": "Approved Continuity superseded for correction", "time": superseded_commit.get("superseded_at") or superseded_commit.get("committed_at"),
                             "sha": superseded_commit["accepted_content_sha256"], "version": superseded_commit["accepted_version_id"],
                             "reason": superseded_commit.get("supersession_reason"), "mode": superseded_commit.get("supersession_mode"),
                             "commit_id": superseded_commit.get("commit_id")})
        if commit:
            sha = commit["accepted_content_sha256"]
            version = commit["accepted_version_id"]
            if (gid, version) not in versions or versions[(gid, version)][0] != sha:
                raise ValueError("Approved chapter does not match its recorded version.")
            state = "Approved Continuity"
            timeline.append({"title": state, "time": commit["committed_at"], "sha": sha, "version": version})
        for reopening in reopenings_by_generation.get(gid, []):
            timeline.append({"title": "Chapter correction cycle opened", "time": reopening.get("reopened_at"),
                             "version": reopening.get("accepted_version_id"), "sha": reopening.get("accepted_content_sha256"),
                             "reason": reopening.get("reason"), "mode": reopening.get("mode"), "status": reopening.get("status"),
                             "replacement_commit_id": reopening.get("replacement_commit_id")})
        for row in resolution_rows[gid]:
            timeline.append({"title": "Author resolved a rule", "time": row["created_at"], "version": row["content_version_id"],
                             "sha": row["content_sha256"], "note": row["author_note"], "rule": row["rule_instruction"]})
        draft = {"id": gid, "chapter": r["chapter_number"], "created": r["recorded_at"],
                 "provider": r["provider_id"], "model": r["model_id"], "state": state, "version": version, "sha": sha,
                 "origin": dict(Counter(versions[(gid, version)][1])), "events": timeline}
        result.append(draft)
        by_generation[gid] = draft
    for path in sorted((root / "usage/semantic_validation_receipts").glob("semval_*.json")):
        overview = project_loader.read_json(path)
        gid = overview.get("generation_id")
        if gid not in by_generation:
            continue
        r = semantic.get_receipt(project_id, path.stem)
        if r.get("project_id") != project_id or r.get("semantic_validation_id") != path.stem:
            raise ValueError("Semantic receipt identity mismatch.")
        version, sha = r["content_version_id"], r["content_sha256"]
        prior = versions.get((gid, version))
        if not prior or prior[0] != sha:
            warnings.append(f"Evidence for {version} cannot be matched to saved prose.")
            continue
        local = r["provider_id"] == "ollama_local"
        batches = (r.get("local_execution") or {}).get("batches")
        item = {"title": "Local revalidation" if local else "Escalated to provider", "time": r["completed_at"],
                "version": version, "sha": sha, "model": r.get("model_id"), "receipt": r["semantic_validation_id"],
                "outcome": r.get("provider_status"), "cards": [selected(v, "rule_id verdict rationale operationally_unevaluated") for v in r["verdicts"]]}
        if local and batches is not None:
            item["executions"] = sum(len(b.get("executions") or []) for b in batches)
            item["reused_batches"] = sum(bool(b.get("reused_from")) for b in batches)
        if not local:
            item["batches"] = [selected(u, "usage_event_id semantic_validation_batch_index actual_cost currency actual_input_tokens actual_output_tokens provider_stop_reason")
                               for u in usage_by_gen[gid] if u.get("semantic_validation_id") == r["semantic_validation_id"]]
        by_generation[gid]["events"].append(item)
    for file in sorted((root / "author_ledger_checks").glob("*.json")):
        raw = file.read_bytes()
        if hashlib.sha256(raw).hexdigest() != file.stem:
            raise ValueError("Recorded check outcome failed its integrity check.")
        check = json.loads(raw)
        draft = by_generation.get(check["generation"])
        if not draft:
            continue
        rows = draft["events"]
        match = next((e for e in rows if e.get("receipt") and e["receipt"] == check.get("receipt")), None)
        edit = next((e for e in rows if e.get("diff") and e.get("version") == check.get("version")), None)
        if check["operation"] == "generate" and not check["replay"]:
            entry = rows[0]
        elif edit and check["write"] != "no_op" and not check["replay"]:
            entry = edit
            entry["title"] = "Saved revision and revalidated"
        else:
            entry = {"title":"Revalidated saved draft", "time":check["time"], "version":check["version"]}
            rows.append(entry)
        entry["outcome"] = "Prior receipt reused" if check["replay"] else check["status"]
        if check.get("reason"):
            entry["notice"] = check["reason"]
        if match and not check["replay"]:
            entry.update(selected(match,"receipt model executions reused_batches cards"))
            rows.remove(match)
        if check["cards"]:
            entry["snapshot"] = check["cards"]
    for draft in result:
        draft["events"].sort(key=lambda e: e["time"])
        charges = usage_by_gen[draft["id"]]
        linked = {b["usage_event_id"] for e in draft["events"] for b in e.get("batches", [])}
        for u in charges:
            if u.get("operation_kind") == "semantic_validation" and u["usage_event_id"] not in linked:
                draft["events"].append({"title": "Provider check with no completed receipt", "time": u.get("recorded_at", ""),
                                        "model": u.get("model_id"), "outcome": output_limit_message(u) if u.get("provider_stop_reason") in OUTPUT_LIMITS else "No completed validation result was saved.",
                                        "batches": [selected(u, "usage_event_id actual_cost currency actual_input_tokens actual_output_tokens")]})
        draft["events"].sort(key=lambda e: e["time"])
    result.sort(key=lambda d: (d["chapter"], d["created"], d["id"]))
    counts = defaultdict(Decimal)
    for gid in by_generation:
        for u in usage_by_gen[gid]:
            counts[u["currency"]] += Decimal(str(u["actual_cost"]))
    attempts = []
    for path in (root / "usage/provider_execution_intents").glob("*.json"):
        intent = project_loader.read_json(path)
        identity = intent.get("identity") or {}
        gid = intent.get("generation_id")
        if gid in excluded or gid in by_generation or identity.get("book_number") != number or (chapter and identity.get("chapter_number") != chapter):
            continue
        charges = [u for u in usage_by_gen[gid] if not u.get("semantic_validation_id") and u.get("operation_kind") != "semantic_validation"]
        message, _ = attempt_outcome(intent, charges)
        attempts.append({"generation": gid, "chapter": identity.get("chapter_number"), "time": intent.get("created_at"),
                         "explanation": message,
                         "model": identity.get("model_id"), "status": intent.get("state") or intent.get("status"),
                         "usage": [selected(u, "actual_cost currency provider_stop_reason") for u in charges]})
    return {"project": project_id, "name": manifest.project_name, "number": number, "attempts": attempts,
            "book_title": titles.get(number), "chapter_titles": chapter_titles,
            "chapter_decorators": chapter_decorators,
            "books": manifest.book_count, "chapters": manifest.chapters_per_book,
            "chapter": chapter, "drafts": result, "texts": texts, "warnings": warnings,
            "recorded_cost": {k: str(v) for k,v in counts.items()}}


