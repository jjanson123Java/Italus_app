from __future__ import annotations

from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
from typing import Any
import re


ENV_MODEL_ROOT = "ITALUS_SEMANTIC_ENTAILMENT_MODEL_PATH"
DEFAULT_MODEL_ROOT = Path("data") / "models" / "nli-deberta-v3-xsmall-onnx"
MODEL_FILENAME = Path("onnx") / "model_int8.onnx"

ENTAILMENT_MINIMUM = 0.80
CONTRADICTION_MINIMUM = 0.80
MINIMUM_MARGIN = 0.20


class LocalSemanticEntailmentUnavailable(RuntimeError):
    pass


def _present_participle(word: str) -> str:
    value = str(word or "").strip()
    folded = value.casefold()
    irregular = {"is": "being", "are": "being", "has": "having", "does": "doing"}
    if folded in irregular:
        return irregular[folded]
    if folded.endswith("ie") and len(value) > 2:
        return value[:-2] + "ying"
    if folded.endswith("e") and not folded.endswith(("ee", "ye", "oe")):
        return value[:-1] + "ing"
    if folded.endswith("s") and len(value) > 3:
        return _present_participle(value[:-1])
    if re.search(r"[^aeiou][aeiou][^aeiouwxy]$", folded) and len(value) <= 5:
        return value + value[-1] + "ing"
    return value + "ing"


def rule_category_hypotheses(
    governed_entity_labels: list[str],
    category: str,
) -> list[str]:
    subject = " and ".join(
        str(value or "").strip()
        for value in governed_entity_labels
        if str(value or "").strip()
    ) or "the governed entity"
    exact_category = str(category or "").strip(" .")
    if not exact_category:
        return []
    information_match = re.fullmatch(
        r"This\s+text\s+adds\s+new\s+information\s+about\s+(.+?)['’]s\s+(.+)",
        exact_category,
        re.IGNORECASE,
    )
    if information_match:
        owner = information_match.group(1).strip()
        attribute = information_match.group(2).strip()
        return [
            f"{owner}'s {attribute} is described.",
            f"{owner} has a described {attribute} detail.",
        ]
    statement_match = re.fullmatch(
        r"Any\s+statement\s+that\s+(.+)",
        exact_category,
        re.IGNORECASE,
    )
    if statement_match:
        # "Any statement that ..." is planner metadata, not part of the
        # prohibited fact. Feed the direct positive proposition to NLI so a
        # literal role disclosure is not compared with an awkward statement
        # *about* statements.
        return [statement_match.group(1).strip(" .") + "."]
    interpretation_match = re.fullmatch(
        r"Any\s+(.+?)\s+interpretation\s+of\s+(.+)",
        exact_category,
        re.IGNORECASE,
    )
    if interpretation_match:
        interpretation_kinds = [
            re.sub(r"^\s*(?:and|or)\s+", "", item, flags=re.IGNORECASE).strip()
            for item in re.split(
                r"\s*,\s*|\s+or\s+",
                interpretation_match.group(1),
                flags=re.IGNORECASE,
            )
            if item.strip()
        ]
        interpreted_subject = interpretation_match.group(2).strip(" .")
        return list(dict.fromkeys(
            hypothesis
            for interpretation_kind in interpretation_kinds
            for hypothesis in (
                f"{interpreted_subject} is {interpretation_kind}.",
                f"The text portrays {interpreted_subject} as {interpretation_kind}.",
            )
        ))
    possessive_owner = next(
        (
            str(label or "").strip()
            for label in governed_entity_labels
            if str(label or "").strip()
            and re.match(
                r"^" + re.escape(str(label).strip()) + r"['’]s\s+",
                exact_category,
                re.IGNORECASE,
            )
        ),
        "",
    )
    if possessive_owner:
        governed_detail = re.sub(
            r"^" + re.escape(possessive_owner) + r"['’]s\s+",
            "",
            exact_category,
            count=1,
            flags=re.IGNORECASE,
        )
        detail_alternatives = [
            item.strip()
            for item in re.split(r"\s+or\s+", governed_detail, flags=re.IGNORECASE)
            if item.strip()
        ] or [governed_detail]
        return list(dict.fromkeys(
            hypothesis
            for detail in detail_alternatives
            for hypothesis in (
                f"{possessive_owner}'s {detail} is described.",
                f"The text reveals {possessive_owner}'s {detail}.",
            )
        ))
    if re.match(r"^(?:this|the)\s+text\b", exact_category, re.IGNORECASE):
        return [exact_category + "."]
    subject_prefix = next(
        (
            label for label in governed_entity_labels
            if str(label or "").strip()
            and exact_category.casefold().startswith(
                str(label).strip().casefold() + " "
            )
        ),
        "",
    )
    if subject_prefix:
        depicted_category = re.sub(
            r"\s+is\s+",
            " ",
            exact_category,
            count=1,
            flags=re.IGNORECASE,
        )
        return list(dict.fromkeys([
            f"This text depicts {depicted_category}.",
            f"This text states that {exact_category}.",
            f"{exact_category}.",
        ]))
    first, separator, remainder = exact_category.partition(" ")
    participle = _present_participle(first)
    gerund_phrase = participle + (separator + remainder if separator else "")
    return list(dict.fromkeys([
        f"This text describes {exact_category} by {subject}.",
        f"This text describes this behavior by {subject}: {exact_category}.",
        f"This text describes {subject} {gerund_phrase}.",
    ]))


def rule_category_actor_hypotheses(
    governed_entity_labels: list[str],
    category: str,
) -> list[str]:
    """Express category ownership separately from category meaning.

    A sentence may mention both an observer and a governed entity.  Meaning
    entailment alone can then reverse the semantic roles (for example, Luca
    sees Italus becomes remote vision *by Italus*).  This second hypothesis
    asks whether the governed entity performs or experiences the category.
    Its wording is rule-derived and contains no project or genre vocabulary.
    """
    subject = " and ".join(
        str(value or "").strip()
        for value in governed_entity_labels
        if str(value or "").strip()
    ) or "the governed entity"
    exact_category = str(category or "").strip(" .")
    if not exact_category:
        return []
    possessive_owner = next(
        (
            str(label or "").strip()
            for label in governed_entity_labels
            if str(label or "").strip()
            and re.match(
                r"^" + re.escape(str(label).strip()) + r"['’]s\s+",
                exact_category,
                re.IGNORECASE,
            )
        ),
        "",
    )
    if possessive_owner:
        # A possessive fact category already binds the fact to its governed
        # owner ("Farovald's lifespan"). Reuse its declarative entailment
        # hypotheses rather than converting a fact into the nonsensical
        # action form "performed or experienced by Farovald".
        return rule_category_hypotheses(
            governed_entity_labels,
            exact_category,
        )
    return [
        f"The {exact_category} is performed or experienced by {subject}.",
    ]


def configured_model_root() -> Path:
    configured = str(os.environ.get(ENV_MODEL_ROOT) or "").strip()
    return Path(configured) if configured else DEFAULT_MODEL_ROOT


def _model_digest(paths: tuple[Path, Path, Path]) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode("utf-8"))
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    return digest.hexdigest()


def get_status(*, model_root: str | Path | None = None) -> dict[str, Any]:
    root = Path(model_root) if model_root is not None else configured_model_root()
    required = _required_files(root)
    missing = [str(path.resolve()) for path in required if not path.is_file()]
    status: dict[str, Any] = {
        "configured": True,
        "ready": False,
        "model_root": str(root.resolve()),
        "missing_files": missing,
        "model_digest": "",
    }
    if missing:
        status["reason"] = "model_files_missing"
        return status
    try:
        _load(str(root.resolve()))
        status["model_digest"] = _model_digest(required)
    except LocalSemanticEntailmentUnavailable as exc:
        status["reason"] = "model_load_failed"
        status["error"] = str(exc)
        return status
    status["ready"] = True
    status["reason"] = "ready"
    return status


def require_readiness(*, model_root: str | Path | None = None) -> dict[str, Any]:
    status = get_status(model_root=model_root)
    if not status["ready"]:
        detail = status.get("error") or ", ".join(status["missing_files"])
        raise LocalSemanticEntailmentUnavailable(
            "The local semantic entailment model is unavailable: " + str(detail)
        )
    return status


def _required_files(model_root: Path) -> tuple[Path, Path, Path]:
    return (
        model_root / "tokenizer.json",
        model_root / "config.json",
        model_root / MODEL_FILENAME,
    )


@lru_cache(maxsize=4)
def _load(model_root_text: str) -> tuple[Any, Any, dict[str, int]]:
    model_root = Path(model_root_text)
    tokenizer_path, config_path, model_path = _required_files(model_root)
    missing = [str(path) for path in (tokenizer_path, config_path, model_path) if not path.is_file()]
    if missing:
        raise LocalSemanticEntailmentUnavailable(
            "The local semantic entailment model is unavailable: " + ", ".join(missing)
        )
    try:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(str(tokenizer_path))
        session = ort.InferenceSession(
            str(model_path),
            providers=["CPUExecutionProvider"],
        )
        config = json.loads(config_path.read_text(encoding="utf-8"))
        labels = {
            str(label).casefold(): int(index)
            for index, label in (config.get("id2label") or {}).items()
        }
    except LocalSemanticEntailmentUnavailable:
        raise
    except Exception as exc:
        raise LocalSemanticEntailmentUnavailable(
            f"The local semantic entailment model could not be loaded: {exc}"
        ) from exc
    if set(labels) != {"contradiction", "entailment", "neutral"}:
        raise LocalSemanticEntailmentUnavailable(
            "The local semantic entailment model has an unsupported label mapping."
        )
    return tokenizer, session, labels


def classify(
    premise: str,
    hypothesis: str,
    *,
    model_root: str | Path | None = None,
) -> dict[str, Any]:
    exact_premise = str(premise or "").strip()
    exact_hypothesis = str(hypothesis or "").strip()
    if not exact_premise or not exact_hypothesis:
        raise ValueError("Both premise and hypothesis are required for semantic entailment.")
    root = Path(model_root) if model_root is not None else configured_model_root()
    tokenizer, session, labels = _load(str(root.resolve()))
    try:
        import numpy as np

        encoded = tokenizer.encode(exact_premise, exact_hypothesis)
        values = {
            "input_ids": np.asarray([encoded.ids], dtype=np.int64),
            "attention_mask": np.asarray([encoded.attention_mask], dtype=np.int64),
        }
        inputs = {
            item.name: values[item.name]
            for item in session.get_inputs()
            if item.name in values
        }
        logits = session.run(None, inputs)[0][0]
        probabilities = np.exp(logits - logits.max())
        probabilities /= probabilities.sum()
    except Exception as exc:
        raise LocalSemanticEntailmentUnavailable(
            f"The local semantic entailment check could not complete: {exc}"
        ) from exc
    scores = {
        label: float(probabilities[index])
        for label, index in labels.items()
    }
    entailment = scores["entailment"]
    contradiction = scores["contradiction"]
    neutral = scores["neutral"]
    next_best = max(contradiction, neutral)
    if entailment >= ENTAILMENT_MINIMUM and entailment - next_best >= MINIMUM_MARGIN:
        classification = "ENTAILMENT"
    elif contradiction >= CONTRADICTION_MINIMUM and contradiction - max(entailment, neutral) >= MINIMUM_MARGIN:
        classification = "CONTRADICTION"
    else:
        classification = "NEUTRAL"
    return {
        "classification": classification,
        "probabilities": scores,
        "model_root": str(root.resolve()),
    }
