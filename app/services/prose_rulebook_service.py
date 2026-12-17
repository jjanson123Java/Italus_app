"""
System prose-generation rulebook boundary.

The rulebook is application-owned prose-mechanics policy. It is not Canon,
Author Voice, Chapter Plan state, or POV state. Chapter Knowledge Pack
compilation embeds this rulebook so later Prompt Builder routing and candidate
validation receive the same deterministic prose-mechanics contract.
"""

from __future__ import annotations

import hashlib
from copy import deepcopy
from pathlib import Path
import re
from typing import Any


PROSE_RULEBOOK_SERVICE_MARKER = "system-prose-generation-rulebook-20261121"
PROSE_RULEBOOK_VERSION = "1.2"
PROVIDER_GENERATION_RULEBOOK_VERSION = "1.2-writer-v1"
PROSE_RULEBOOK_FILENAME = "generic_prose_generation_rulebook_v1_2.md"
HUMANIZATION_ADDENDUM_VERSION = "human-variation-v1-20261209"
HUMANIZATION_ADDENDUM_MARKER = (
    f"ITALUS_HUMANIZATION_ADDENDUM: {HUMANIZATION_ADDENDUM_VERSION}"
)
PROSE_RULEBOOK_PATH = (
    Path(__file__).resolve().parents[1] / "rules" / PROSE_RULEBOOK_FILENAME
)

QUANTITATIVE_METRICS = {
    "word_count": {
        "minimum": 4000,
        "hard_fail_below_minimum": True,
    },
    "em_dashes": {
        "preferred_minimum": 0,
        "preferred_maximum": 6,
        "hard_maximum": 8,
    },
    "semicolons": {
        "preferred_minimum": 0,
        "preferred_maximum": 10,
        "hard_maximum": 15,
    },
    "colons": {
        "hard_maximum": 3,
    },
    "ellipses": {
        "hard_maximum": 4,
        "must_be_narratively_justified": True,
    },
    "similes": {
        "hard_maximum": 12,
    },
}

DETERMINISTIC_METRICS = frozenset(
    {
        "word_count",
        "em_dashes",
        "semicolons",
        "colons",
        "ellipses",
    }
)
MANUAL_METRICS = frozenset({"similes"})
_WORD_RE = re.compile(r"\b[\w\u2019'-]+\b", flags=re.UNICODE)


class ProseRulebookError(RuntimeError):
    """Raised when the application-owned prose rulebook cannot be loaded."""


def get_prose_rulebook_contract() -> dict[str, Any]:
    """Return the immutable application-owned prose rulebook contract."""

    if not PROSE_RULEBOOK_PATH.exists():
        raise ProseRulebookError(
            f"Prose generation rulebook is missing: {PROSE_RULEBOOK_PATH}"
        )

    text = PROSE_RULEBOOK_PATH.read_text(encoding="utf-8").strip()
    if not text:
        raise ProseRulebookError("Prose generation rulebook is empty.")

    return {
        "service": PROSE_RULEBOOK_SERVICE_MARKER,
        "version": PROSE_RULEBOOK_VERSION,
        "filename": PROSE_RULEBOOK_FILENAME,
        "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "quantitative_metrics": QUANTITATIVE_METRICS,
        "prompt_text": text,
        "humanization_addendum_version": (
            HUMANIZATION_ADDENDUM_VERSION
            if HUMANIZATION_ADDENDUM_MARKER in text
            else ""
        ),
        "humanization_observations_blocking": False,
    }


def humanization_addendum_enabled() -> bool:
    """Return whether the active rulebook enables optional prose observations."""

    return bool(get_prose_rulebook_contract()["humanization_addendum_version"])


def get_effective_prose_rulebook_contract(
    project_target_words: int | None,
) -> dict[str, Any]:
    """Return the rulebook with its project-specific effective word minimum."""

    contract = get_prose_rulebook_contract()
    metrics = deepcopy(contract["quantitative_metrics"])
    try:
        configured = int(project_target_words or 0)
    except (TypeError, ValueError):
        configured = 0
    if configured > 0:
        metrics["word_count"]["minimum"] = configured
        metrics["word_count"]["minimum_source"] = "project_manifest"
    else:
        metrics["word_count"]["minimum_source"] = "rulebook_default"
    contract["quantitative_metrics"] = metrics
    return contract


def _remove_markdown_section(text: str, section_number: int) -> str:
    pattern = re.compile(
        rf"(?ms)^## {section_number}\. .*?(?=^## \d+[A-Z]?\. |\Z)"
    )
    return pattern.sub("", text)


def get_provider_generation_rulebook_contract(
    *,
    minimum_words: int,
    drafting_target_words: int,
) -> dict[str, Any]:
    """Return the writer-facing subset of the prose rulebook.

    The complete rulebook remains the application and validator authority.
    Provider authoring calls receive only instructions that help write prose;
    validator classifications, evidence policy, and repair-state definitions
    are deliberately excluded from the composition system prompt.
    """

    minimum = int(minimum_words)
    drafting_target = int(drafting_target_words)
    if minimum < 1 or drafting_target < minimum:
        raise ProseRulebookError("Provider word contract is invalid.")

    source = get_prose_rulebook_contract()
    text = str(source["prompt_text"])
    concise_metrics = f"""## 3. QUANTITATIVE WRITING CONTRACT

This is the single provider-facing word-count contract for the current authoring call.

- Provider completion floor: {drafting_target:,} words. A shorter provider response is incomplete.
- Drafting target: {drafting_target:,} words. Draft toward this target; do not stop at a lower internally measured acceptance floor.
- No hard maximum is imposed unless the project explicitly supplies one.
- The provider output-token ceiling is capacity, not a requested prose length.
- Return prose only. Do not report counts or a compliance table; Italus measures the completed text.

| Metric | Writing limit |
|---|---|
| Word Count | At least {drafting_target:,} provider-returned words |
| Em-dashes | 0–6 preferred, hard maximum 8 |
| Semicolons | 0–10 preferred, hard maximum 15 |
| Colons | Sparingly, hard maximum 3 |
| Ellipses | Narratively justified only, hard maximum 4 |
| Similes | Hard maximum 12 |

If the draft is short, expand authorized action, dialogue, setting interaction,
or consequence already required by the Chapter Plan. Do not invent Canon,
events, knowledge, or filler merely to reach the target.
"""
    text = re.sub(
        r"(?ms)^## 3\. QUANTITATIVE METRICS.*?(?=^## 4\. GRAMMAR)",
        concise_metrics + "\n",
        text,
    )
    text = re.sub(
        r"(?ms)^### Nonblocking Editorial Observations.*?(?=^## 11\. DIALOGUE MECHANICS)",
        "",
        text,
    )
    text = text.replace(
        "Final prose reaches the effective project minimum, using 4,000 words only as the default when no positive project target is configured.",
        f"Final prose reaches the provider completion floor of {drafting_target:,} words.",
    )
    for number in (18, 19, 21, 22, 23):
        text = _remove_markdown_section(text, number)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {
        "service": PROSE_RULEBOOK_SERVICE_MARKER,
        "version": PROVIDER_GENERATION_RULEBOOK_VERSION,
        "audience": "provider_generation",
        "source_rulebook_version": source["version"],
        "source_rulebook_sha256": source["sha256"],
        "sha256": digest,
        "quantitative_metrics": deepcopy(source["quantitative_metrics"]),
        "minimum_words": minimum,
        "drafting_target_words": drafting_target,
        "prompt_text": text,
        "humanization_addendum_version": source["humanization_addendum_version"],
        "humanization_observations_blocking": False,
    }


def measure_prose(text: str) -> dict[str, int]:
    """Return the single application-owned deterministic prose measurements.

    Word counting intentionally matches the candidate-validation migration
    baseline: word-like tokens may contain apostrophes/hyphens, while
    punctuation limits count literal punctuation marks in the exact text.
    """

    if not isinstance(text, str):
        raise ProseRulebookError("Prose candidate must be text.")

    return {
        "word_count": len(_WORD_RE.findall(text)),
        "em_dashes": text.count("\u2014"),
        "semicolons": text.count(";"),
        "colons": text.count(":"),
        "ellipses": text.count("\u2026") + text.count("..."),
    }


def deterministic_metric_result(
    metric_name: str,
    measurement: int,
    metric_contract: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate one deterministic metric against its embedded contract."""

    name = str(metric_name or "").strip()
    if name not in DETERMINISTIC_METRICS:
        raise ProseRulebookError(
            f"Metric is not deterministically evaluable: {name or '<missing>'}"
        )
    if not isinstance(metric_contract, dict):
        raise ProseRulebookError(f"Metric contract is invalid: {name}")

    if name == "word_count":
        minimum = int(metric_contract.get("minimum") or 0)
        if minimum < 1:
            raise ProseRulebookError("word_count minimum is missing or invalid")
        hard_maximum = int(metric_contract.get("hard_maximum") or 0)
        if hard_maximum and hard_maximum < minimum:
            raise ProseRulebookError("word_count hard_maximum is below minimum")
        passed = int(measurement) >= minimum and (
            not hard_maximum or int(measurement) <= hard_maximum
        )
        return {
            "metric": name,
            "measurement": int(measurement),
            "operator": "bounded_range" if hard_maximum else "minimum",
            "threshold": {"minimum": minimum, "hard_maximum": hard_maximum} if hard_maximum else minimum,
            "passed": passed,
            "message": (
                f"Word count is {int(measurement)}; minimum is {minimum}"
                + (f" and hard maximum is {hard_maximum}." if hard_maximum else ".")
            ),
        }

    hard_maximum = metric_contract.get("hard_maximum")
    try:
        maximum = int(hard_maximum)
    except (TypeError, ValueError) as exc:
        raise ProseRulebookError(
            f"{name} hard_maximum is missing or invalid"
        ) from exc
    if maximum < 0:
        raise ProseRulebookError(f"{name} hard_maximum is invalid")

    passed = int(measurement) <= maximum
    return {
        "metric": name,
        "measurement": int(measurement),
        "operator": "hard_maximum",
        "threshold": maximum,
        "passed": passed,
        "message": (
            f"{name.replace('_', ' ').title()} count is {int(measurement)}; "
            f"hard maximum is {maximum}."
        ),
    }


def evaluate_deterministic_metrics(
    text: str,
    metrics_contract: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Evaluate every supported deterministic metric in one exact candidate."""

    if not isinstance(metrics_contract, dict):
        raise ProseRulebookError("quantitative_metrics contract is invalid")

    measurements = measure_prose(text)
    results: dict[str, dict[str, Any]] = {}
    for name in sorted(DETERMINISTIC_METRICS):
        contract = metrics_contract.get(name)
        if not isinstance(contract, dict):
            raise ProseRulebookError(
                f"quantitative_metrics is missing deterministic metric: {name}"
            )
        results[name] = deterministic_metric_result(
            name,
            measurements[name],
            contract,
        )
    return results
