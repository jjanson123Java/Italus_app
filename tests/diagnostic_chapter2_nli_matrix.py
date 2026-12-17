from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np
import onnxruntime as ort
from transformers import AutoTokenizer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from app.services import semantic_entity_routing_service as routing
from app.services.candidate_semantic_validation_execution_service import (
    build_semantic_provider_input,
)
from app.services.validation_service import validate_generation_candidate
from tests.http_chapter2_rule_matrix_e2e import SCENARIOS

MODEL_ROOT = ROOT / "data" / "models" / "nli-deberta-v3-xsmall-onnx"
GENERATION = "gen_34e2af5c80634ac152ab98ab8de8d16c"


def _hypotheses(assertion: dict) -> list[str]:
    subjects = list(assertion.get("governed_entity_labels") or [])
    subject = " and ".join(subjects) or "the governed entity"
    categories = list(assertion.get("forbidden_categories") or [])
    proposition = str(assertion.get("proposition") or "").strip(" .")
    values = list(categories)
    if proposition and proposition not in values:
        values.append(proposition)
    result = []
    for value in values:
        value = str(value).strip(" .")
        if not value:
            continue
        result.extend([
            f"This text describes {value} by {subject}.",
            f"This text describes this behavior by {subject}: {value}.",
        ])
    return list(dict.fromkeys(result))


def main() -> None:
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ROOT, local_files_only=True)
    session = ort.InferenceSession(str(MODEL_ROOT / "onnx" / "model_int8.onnx"))
    validation = validate_generation_candidate("italus-saga", GENERATION)
    provider_input = build_semantic_provider_input(validation, include_local_resolved=True)
    assertions = {}
    for rule in provider_input["rules"]:
        for clause in (rule.get("grounding_contract") or {}).get("clauses") or []:
            if clause.get("kind") != "forbidden_absence":
                continue
            assertion = routing.compile_typed_assertion(rule, clause)
            assertions.setdefault(rule["rule_id"], []).append(assertion)

    rows = []
    for scenario, premise, expected in SCENARIOS[:-2]:
        for rule_id, rule_assertions in assertions.items():
            best = {"entailment": -1.0}
            for assertion in rule_assertions:
                for hypothesis in _hypotheses(assertion):
                    encoded = tokenizer(premise, hypothesis, return_tensors="np", truncation=True)
                    inputs = {
                        item.name: encoded[item.name].astype(np.int64)
                        for item in session.get_inputs()
                    }
                    logits = session.run(None, inputs)[0][0]
                    probabilities = np.exp(logits - logits.max())
                    probabilities /= probabilities.sum()
                    if float(probabilities[1]) > best["entailment"]:
                        best = {
                            "entailment": round(float(probabilities[1]), 6),
                            "contradiction": round(float(probabilities[0]), 6),
                            "neutral": round(float(probabilities[2]), 6),
                            "hypothesis": hypothesis,
                        }
            rows.append({
                "scenario": scenario,
                "rule_id": rule_id,
                "expected": rule_id in expected,
                **best,
            })
    expected_rows = [row for row in rows if row["expected"]]
    unexpected_rows = sorted(
        (row for row in rows if not row["expected"]),
        key=lambda row: row["entailment"],
        reverse=True,
    )[:15]
    print(json.dumps({
        "expected": expected_rows,
        "highest_unexpected": unexpected_rows,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
