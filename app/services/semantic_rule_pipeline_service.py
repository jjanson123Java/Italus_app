from __future__ import annotations

from copy import deepcopy
from difflib import SequenceMatcher
import hashlib
import re
import unicodedata
from typing import Any


STATUS_VALUES = {"PASS", "FAIL", "REVIEW", "NOT_EVALUATED"}
MODEL_CLASSIFICATIONS = {"COMPLIANT", "VIOLATION", "REVIEW"}

_PRESENCE_TYPES = {"REQUIRED_PARTICIPANTS", "REQUIRED_LOCATIONS"}
_POSITIVE_TYPES = {
    "REQUIRED_EVENTS", "REQUIRED_EVENT_SEQUENCE", "CANON_FACT", "CHAPTER_EVENT",
    "CHAPTER_KICKOFF_REQUIREMENT", "CHAPTER_OBJECTIVE_REQUIREMENT",
    "CHAPTER_DIRECTION",
}
_NEGATIVE_TYPES = {"CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL", "FORBIDDEN_FUTURE_KNOWLEDGE"}
_SEMANTIC_STOPWORDS = {
    "a", "an", "and", "any", "as", "at", "be", "before", "by", "call", "chapter", "confirm",
    "current", "do", "does", "exact", "for", "from", "full", "in", "is", "it", "later", "may",
    "not", "of", "on", "or", "present", "prose", "reveal", "rule", "state", "the", "this", "to",
    "use", "with",
}

_SEMANTIC_ANCHOR_EXCLUSIONS = {
    "Any", "Avoid", "Book", "Chapter", "Confirm", "Do", "Keep", "Never", "No",
    "Preserve", "Review", "Show", "The", "This",
}


def exact_subject_predicate_binding(
    subject_text: str,
    predicate_text: str,
    evidence_text: str,
) -> bool:
    """Require the governed subject to precede and bind the exact predicate."""
    subject = str(subject_text or "").strip()
    predicate = str(predicate_text or "").strip()
    evidence = str(evidence_text or "")
    if not subject or not predicate or subject not in evidence or predicate not in evidence:
        return False
    predicate_at = evidence.find(predicate)
    subject_positions = [match.start() for match in re.finditer(
        r"(?<!\w)" + re.escape(subject) + r"(?!\w)", evidence, re.IGNORECASE,
    )]
    if predicate.casefold().startswith(subject.casefold()) and predicate_at in subject_positions:
        return True
    return any(
        subject_at <= predicate_at
        and predicate_at - (subject_at + len(subject)) <= 96
        for subject_at in subject_positions
    )


def compile_rule_contract(rule: dict[str, Any]) -> dict[str, Any]:
    rule_type = str(rule.get("rule_type") or "").upper()
    metric = str((rule.get("parameters") or {}).get("metric") or "").lower()
    if rule_type == "POV_CONTRACT":
        family = "pov"
    elif rule_type == "STORY_CONTROL_COMPLIANCE":
        family = "compound"
    elif rule_type in _PRESENCE_TYPES:
        family = "deterministic_presence"
    elif rule_type in _NEGATIVE_TYPES:
        family = "negative_semantic"
    elif rule_type in _POSITIVE_TYPES:
        family = "positive_semantic"
    elif rule_type == "PROSE_HEURISTIC_METRIC" and metric:
        family = "semantic_metric"
    elif rule_type.startswith("PROSE_"):
        family = "semantic_prose"
    else:
        family = "semantic"
    return {
        "rule_id": str(rule.get("rule_id") or ""),
        "rule_type": rule_type,
        "family": family,
        "scope": "chapter",
        "requires_complete_context": family in {"pov", "compound", "positive_semantic"},
        "allows_author_resolution": family not in {"deterministic_presence"},
    }


def normalize_semantic_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", str(value or ""))
    value = value.replace("\ufeff", "").replace("\u00ad", "")
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[\t ]+", " ", value)
    value = re.sub(r" *\n+ *", " ", value)
    return value.strip()


def _sentence_rows(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for match in re.finditer(r"\S(?:.*?)(?:[.!?](?=\s|$)|$)", text, re.DOTALL):
        excerpt = match.group(0).strip()
        if excerpt:
            left = match.start() + len(match.group(0)) - len(match.group(0).lstrip())
            rows.append({"excerpt": excerpt, "start_offset": left, "end_offset": left + len(excerpt)})
    return rows


def analyze_change(before: str, after: str) -> dict[str, Any]:
    normalized_before = normalize_semantic_text(before)
    normalized_after = normalize_semantic_text(after)
    if normalized_before == normalized_after:
        return {
            "formatting_only": str(before or "") != str(after or ""),
            "semantic_changed_ranges": [],
            "before_sentences": [],
            "after_sentences": [],
        }
    before_rows = _sentence_rows(normalized_before)
    after_rows = _sentence_rows(normalized_after)
    before_values = [row["excerpt"] for row in before_rows]
    after_values = [row["excerpt"] for row in after_rows]
    changed_before: list[str] = []
    changed_after: list[str] = []
    changed_ranges: list[list[int]] = []
    for tag, a, b, c, d in SequenceMatcher(None, before_values, after_values, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        changed_before.extend(before_values[a:b])
        changed_after.extend(after_values[c:d])
        changed_ranges.extend([[row["start_offset"], row["end_offset"]] for row in after_rows[c:d]])
    return {
        "formatting_only": False,
        "semantic_changed_ranges": changed_ranges,
        "before_sentences": changed_before,
        "after_sentences": changed_after,
    }


def _mask_quoted_text(text: str) -> str:
    chars = list(text)
    quote: str | None = None
    for index, char in enumerate(chars):
        if char in {'"', "“", "”"}:
            if quote is None:
                quote = char
            else:
                quote = None
            chars[index] = " "
        elif quote is not None:
            chars[index] = " "
    return "".join(chars)


def deterministic_pov_findings(rule: dict[str, Any], text: str) -> dict[str, Any]:
    parameters = rule.get("parameters") or {}
    pronoun_mode = str(parameters.get("pronoun_mode") or "").lower()
    pov_type = str(parameters.get("pov_type") or "").lower()
    first_person: list[str] = []
    if pronoun_mode == "third_person" or pov_type.startswith("third_person"):
        for row in _sentence_rows(str(text or "")):
            narrative = _mask_quoted_text(row["excerpt"])
            if re.search(r"(?:^|[.!?]\s+)I\s+(?:am|was|were|had|have|knew|know|felt|feel|thought|think|saw|see|heard|hear|wanted|want|remembered|remember)\b", narrative):
                first_person.append(row["excerpt"])
    return {"first_person_narration": first_person}


def pov_edit_requires_semantic_review(rule: dict[str, Any], changed_sentences: list[str]) -> bool:
    text = " ".join(str(value or "") for value in changed_sentences)
    if deterministic_pov_findings(rule, text)["first_person_narration"]:
        return True
    narrative = _mask_quoted_text(text)
    interior_cues = re.compile(
        r"\b(?:think|thinks|thought|know|knows|knew|feel|feels|felt|remember|remembers|remembered|"
        r"want|wants|wanted|wish|wishes|wished|fear|fears|feared|hope|hopes|hoped|realize|realizes|"
        r"realized|wonder|wonders|wondered|believe|believes|believed|decide|decides|decided|dream|"
        r"dreams|dreamed|secretly|privately|in (?:his|her|their) (?:mind|heart))\b",
        re.IGNORECASE,
    )
    return bool(interior_cues.search(narrative))


def negative_rule_edit_has_candidate_risk(rule: dict[str, Any], changed_text: str) -> bool:
    instruction = str(rule.get("instruction") or "")
    text = str(changed_text or "")
    parameters = rule.get("parameters") or {}
    if (
        parameters.get("continuity_no_replay") is True
        or re.search(
            r"\b(?:do\s+not|never|avoid)\b[^.;]{0,80}\b"
            r"(?:attach|replay|repeat|re-explain|restate|recap)\b",
            instruction,
            re.IGNORECASE,
        )
    ):
        established = re.search(
            r"^(?:treat\s+)?(?P<topic>.+?)\s+as\s+already\s+established\s*;",
            instruction,
            re.IGNORECASE,
        )
        topic_text = established.group("topic") if established else instruction
        topic_terms = _significant_terms(re.sub(r"[-_/`'’]+", " ", topic_text))
        shared_terms = topic_terms & _significant_terms(re.sub(r"[-_/`'’]+", " ", text))
        replay_language = re.search(
            r"\b(?:again|repeated|repeats|replayed|replays|re-explained|re-explains|"
            r"recapped|recaps|rehearsed|rehearses|retold|retells)\b",
            text,
            re.IGNORECASE,
        )
        return len(shared_terms) >= 4 or (len(shared_terms) >= 2 and replay_language is not None)
    onstage = re.search(
        r"\b(?:do not|must not|never)\s+bring\s+(?P<entity>[A-Z][A-Za-z'-]*)\s+onstage\b",
        instruction,
        re.IGNORECASE,
    )
    if onstage:
        entity = onstage.group("entity")
        if not re.search(r"(?<!\w)" + re.escape(entity) + r"(?!\w)", text, re.IGNORECASE):
            return False
        return bool(re.search(
            r"\b(?:appeared|arrived|came|entered|followed|knelt|looked|moved|returned|said|spoke|stood|stepped|walked|watched)\b",
            text,
            re.IGNORECASE,
        ))
    direct = re.search(
        r"\b(?:do not|must not|never)\s+(?:call|name|describe|identify|present|portray)\s+"
        r"(?P<entity>[A-Z][A-Za-z'-]*)\s+(?:as\s+)?(?P<predicate>[^.]+)",
        instruction,
        re.IGNORECASE,
    )
    if direct:
        entity = direct.group("entity")
        predicate = direct.group("predicate")
        phrases = [
            re.sub(r"^(?:a|an|the)\s+", "", part.strip(" ,"), flags=re.IGNORECASE)
            for part in re.split(r",|\bor\b", predicate, flags=re.IGNORECASE)
        ]
        # A distinctive multi-word forbidden title or role is sufficient even
        # when the speaker is intentionally unnamed in the prose. Generic
        # one-word predicates still require the closed entity to be present.
        if any(
            len(_significant_terms(phrase)) >= 2
            and re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text, re.IGNORECASE)
            for phrase in phrases if phrase
        ):
            return True
        if not re.search(r"(?<!\w)" + re.escape(entity) + r"(?!\w)", text, re.IGNORECASE):
            return False
        return any(
            phrase and re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text, re.IGNORECASE)
            for phrase in phrases
        )
    # The remaining negative-rule forms are free author language. Be
    # conservative at the edit-impact boundary: a governed subject appearing
    # in new prose, or two normalized content terms shared by the rule and the
    # edit, requires semantic re-evaluation. This does not declare a failure;
    # it only prevents an earlier PASS from being carried across a potentially
    # relevant edit. Normalize punctuation, possessives and simple plurals so
    # "storm-fragment"/"storm fragment" and "palm"/"palms" do not evade the
    # check. Imperative verbs occasionally projected as fallback entities are
    # discarded here rather than treated as character names.
    ignored_entity_terms = {
        "avoid", "bring", "call", "confirm", "do", "keep", "name", "never",
        "has", "know", "knows", "no", "not", "only", "preserve", "repeat", "reveal",
        "show", "state", "that", "the", "treat", "understand", "understands",
    }
    entities = {
        term
        for term in _closed_entity_terms(rule)
        if term.casefold() not in ignored_entity_terms
    }
    entity_grounded = any(
        re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.IGNORECASE)
        for term in entities
    )
    normalized_instruction = re.sub(r"[-_/`'’]+", " ", instruction.casefold())
    normalized_text = re.sub(r"[-_/`'’]+", " ", text.casefold())
    entity_tokens = {
        token
        for entity in entities
        for token in re.findall(r"[a-z][a-z]{2,}", entity.casefold())
    }
    rule_terms = {
        token
        for token in re.findall(r"[a-z][a-z]{2,}", normalized_instruction)
        if token not in _SEMANTIC_STOPWORDS
        and token not in ignored_entity_terms
        and token not in entity_tokens
    }
    edit_terms = {
        token
        for token in re.findall(r"[a-z][a-z]{2,}", normalized_text)
        if token not in _SEMANTIC_STOPWORDS
    }
    normalized_rule_terms: set[str] = set()
    normalized_edit_terms: set[str] = set()
    for source, target in (
        (rule_terms, normalized_rule_terms),
        (edit_terms, normalized_edit_terms),
    ):
        for token in source:
            target.add(token)
            if len(token) > 4 and token.endswith("ies"):
                target.add(token[:-3] + "y")
            if len(token) > 4 and token.endswith("es"):
                target.add(token[:-2])
            if len(token) > 3 and token.endswith("s"):
                target.add(token[:-1])
    shared_terms = normalized_rule_terms & normalized_edit_terms
    # Entity identity alone is never a rule predicate. A common protagonist
    # may appear in nearly every edited sentence, and treating that name as
    # risk leaks unrelated restrictions into the model evidence window.
    return len(shared_terms) >= 2 or (entity_grounded and len(shared_terms) >= 1)


def negative_rule_edit_requires_semantic_review(
    rule: dict[str, Any],
    changed_text: str,
    *,
    context_text: str = "",
) -> bool:
    """Route potentially relevant edits without declaring a violation.

    Candidate-risk discovery stays strict because it participates in final
    evidence reconciliation. This wider gate answers only whether an earlier
    PASS may be carried across an edit. A governed subject in the changed
    sentence or its immediate reference context requires semantic review even
    when the author used vocabulary that does not overlap the planner rule.
    """
    text = str(changed_text or "").strip()
    if not text:
        return False
    if negative_rule_edit_has_candidate_risk(rule, text):
        return True
    ignored_entity_terms = {
        "avoid", "bring", "call", "confirm", "do", "keep", "name", "never",
        "has", "know", "knows", "no", "not", "only", "preserve", "repeat", "reveal",
        "show", "state", "that", "the", "treat", "understand", "understands",
    }
    entities = {
        term
        for term in _closed_entity_terms(rule)
        if term.casefold() not in ignored_entity_terms
    }
    if not entities:
        return True
    reference_scope = " ".join(value for value in (text, str(context_text or "")) if value)
    return any(
        re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", reference_scope, re.IGNORECASE)
        for term in entities
    )


def build_evidence_catalog(text: str) -> list[dict[str, Any]]:
    content_sha = hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()
    rows = []
    for ordinal, sentence in enumerate(_sentence_rows(str(text or "")), start=1):
        rows.append({
            "evidence_id": f"E{ordinal}",
            "source_id": hashlib.sha256(
                f"{content_sha}:{sentence['start_offset']}:{sentence['end_offset']}".encode("utf-8")
            ).hexdigest(),
            **sentence,
        })
    return rows


def resolve_evidence_ids(evidence_ids: list[str], catalog: list[dict[str, Any]], text: str) -> list[str]:
    by_id = {str(row.get("evidence_id") or ""): row for row in catalog}
    resolved: list[str] = []
    for evidence_id in evidence_ids:
        row = by_id.get(str(evidence_id))
        if row is None:
            raise ValueError("UNRESOLVED_EVIDENCE_ID")
        start = int(row["start_offset"])
        end = int(row["end_offset"])
        excerpt = str(row["excerpt"])
        if str(text or "")[start:end] != excerpt:
            raise ValueError("EVIDENCE_NOT_EXACT_SAVED_TEXT")
        resolved.append(excerpt)
    return resolved


def _significant_terms(value: str) -> set[str]:
    return {
        token.lower()
        for token in re.findall(r"[A-Za-z][A-Za-z'-]{2,}", str(value or ""))
        if token.lower() not in _SEMANTIC_STOPWORDS
    }


def _closed_entity_terms(rule: dict[str, Any]) -> set[str]:
    terms: set[str] = set()
    contract = rule.get("grounding_contract") or {}
    for entity in contract.get("closed_entity_map") or []:
        if not isinstance(entity, dict):
            continue
        for value in [entity.get("label"), *(entity.get("aliases") or []), *(entity.get("authorized_presentations") or [])]:
            if str(value or "").strip():
                terms.add(str(value).strip().lower())
    if not terms:
        instruction = str(rule.get("instruction") or "")
        terms.update(match.lower() for match in re.findall(r"\b[A-Z][A-Za-z'-]{2,}\b", instruction))
    return terms


def reconcile_model_classification(
    rule: dict[str, Any],
    response: dict[str, Any],
    catalog: list[dict[str, Any]],
    text: str,
) -> dict[str, Any]:
    classification = str(response.get("classification") or "").upper()
    if classification not in MODEL_CLASSIFICATIONS:
        return {
            "rule_id": str(rule.get("rule_id") or ""), "status": "REVIEW",
            "reconciliation_code": "INVALID_CLASSIFICATION", "evidence_ids": [],
            "evidence_excerpts": [], "rationale": "The model returned an unsupported classification.",
        }
    evidence_ids = [str(value) for value in response.get("evidence_ids") or []]
    try:
        excerpts = resolve_evidence_ids(evidence_ids, catalog, text)
    except ValueError as exc:
        return {
            "rule_id": str(rule.get("rule_id") or ""), "status": "REVIEW",
            "reconciliation_code": str(exc), "evidence_ids": [], "evidence_excerpts": [],
            "rationale": "The model evidence could not be resolved to the exact saved text.",
        }
    status = {"COMPLIANT": "PASS", "VIOLATION": "FAIL", "REVIEW": "REVIEW"}[classification]
    code = "ACCEPTED"
    contract = compile_rule_contract(rule)
    if status == "FAIL" and contract["family"] == "negative_semantic":
        joined = " ".join(excerpts).lower()
        entities = _closed_entity_terms(rule)
        rule_terms = _significant_terms(str(rule.get("instruction") or ""))
        entity_grounded = not entities or any(term in joined for term in entities)
        predicate_grounded = len(rule_terms & _significant_terms(joined)) >= 2
        if not entity_grounded or not predicate_grounded:
            status = "REVIEW"
            code = "RULE_PREDICATE_NOT_GROUNDED"
    return {
        "rule_id": str(rule.get("rule_id") or ""),
        "status": status,
        "classification": classification,
        "reconciliation_code": code,
        "rationale": str(response.get("rationale") or "").strip(),
        "evidence_ids": evidence_ids,
        "evidence_excerpts": excerpts,
    }


def operational_result(rule_id: str, code: str, rationale: str) -> dict[str, Any]:
    return {
        "rule_id": str(rule_id), "status": "NOT_EVALUATED", "operational_failure": True,
        "code": str(code), "rationale": str(rationale), "evidence_ids": [], "evidence_excerpts": [],
    }


def aggregate_clause_results(rule_id: str, clause_results: list[dict[str, Any]]) -> dict[str, Any]:
    rows = deepcopy(clause_results)
    invalid = [row for row in rows if str(row.get("status") or "") not in STATUS_VALUES]
    if invalid:
        raise ValueError("Clause result contains an unsupported status.")
    failed = [str(row.get("clause_id") or "") for row in rows if row.get("status") == "FAIL"]
    unresolved = [str(row.get("clause_id") or "") for row in rows if row.get("status") == "REVIEW"]
    not_evaluated = [str(row.get("clause_id") or "") for row in rows if row.get("status") == "NOT_EVALUATED"]
    if failed:
        status = "FAIL"
    elif not_evaluated:
        status = "NOT_EVALUATED"
    elif unresolved:
        status = "REVIEW"
    else:
        status = "PASS"
    return {
        "rule_id": str(rule_id), "status": status, "clause_results": rows,
        "failed_clause_ids": failed, "unresolved_clause_ids": unresolved,
        "not_evaluated_clause_ids": not_evaluated,
    }
def nonfigurative_simile_reason(excerpt: str) -> str:
    """Return a genre-neutral grammar reason when a comparison cue is literal.

    These are grammatical uses of ``as`` rather than project vocabulary.  The
    result can exclude a candidate from the simile count, but it never creates
    a story-rule verdict.
    """

    text = " ".join(str(excerpt or "").split())
    patterns = (
        (r"\bas\s+far\s+as\b", "distance or extent"),
        (r"\bas\s+long\s+as\b", "duration or condition"),
        (r"\bas\s+(?:i|you|he|she|we|they)\s+(?:was|were)\s+(?:asked|told|instructed|required)\b", "reported manner"),
        (
            r"\b(?:not\b[^,.!?;]{0,30}|just)\s+as\s+[^,.!?;]{1,60}\s+as\b",
            "literal equality or degree",
        ),
        (
            r"\b(?:exactly|precisely|just)\s+like\s+(?:that|this|it|these|those)\b",
            "literal reference",
        ),
        (
            r"\b(?:person|people|man|woman|boy|girl|traveler|stranger|place|thing|one)\s+like\s+"
            r"(?:that|this|him|her|them|it)\b",
            "categorical reference",
        ),
        (
            r"\bas\s+if\s+(?:i|we|you|they)\s+(?:did\s+not|didn't)\s+have\s+enough\b",
            "idiomatic complaint",
        ),
        (
            r"\bwithout\s+(?:look|appear|seem)\w*\s+as\s+though\b",
            "appearance qualifier",
        ),
        (
            r"\b(?:look|appear|seem|nod)\w*\b[^.!?]{0,60}\bas\s+though\b",
            "inferential or manner clause",
        ),
        (
            r"\bas\s+though\s+(?:whatever|something|someone|it|this|that)\s+"
            r"(?:had|might|could|would)\b",
            "hypothetical causal clause",
        ),
    )
    for pattern, category in patterns:
        if re.search(pattern, text, re.I):
            return f"Italus identified a {category} construction rather than a figurative simile."
    return ""

