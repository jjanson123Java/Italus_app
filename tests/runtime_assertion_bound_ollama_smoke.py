from __future__ import annotations

import json

from app.services import candidate_local_semantic_validation_service as local
from app.services import local_semantic_model_adapter as adapter
from app.services import local_semantic_entailment_adapter as entailment
from app.services import semantic_entity_routing_service as routing


def make_rule(rule_id: str, clause_id: str, instruction: str, entity_id: str, label: str) -> tuple[dict, dict]:
    clause = {
        "clause_id": clause_id,
        "kind": "forbidden_absence",
        "label": instruction,
        "typed_assertion": {"proposition": instruction},
        "subject_labels": [label],
    }
    return ({
        "rule_id": rule_id,
        "rule_type": "CHAPTER_RESTRICTION",
        "instruction": instruction,
        "grounding_contract": {
            "closed_entity_map": [{
                "entity_id": entity_id,
                "label": label,
                "aliases": [],
                "authorized_presentations": [],
            }],
            "clauses": [clause],
        },
    }, clause)


def make_plan(rule: dict, clause: dict, excerpt: str) -> dict:
    plan = routing.build_routing_plan(rule, clause, [{
        "evidence_id": "E1",
        "source_id": "E_runtime_1",
        "excerpt": excerpt,
        "start_offset": 0,
        "end_offset": len(excerpt),
    }], excerpt)
    # Runtime smoke cases represent newly edited prose.  The local pipeline
    # must exercise its current-assertion coverage rather than relying on a
    # broad neutral reader to notice the edit.
    plan["priority_evidence_ids"] = ["E1"]
    plan["new_violation_scope"] = "priority_evidence_only"
    return plan


def run_case(name: str, current_plan: dict, all_plans: list[dict]) -> dict:
    routing.attach_contrast_assertions(all_plans)
    local._attach_semantic_recall_candidates(all_plans)
    result, outputs, transports = local._execute_entity_routing_matrix(
        current_plan,
        adapter.generate_json,
        entailment_classifier=lambda premise, hypothesis: entailment.classify(
            premise,
            hypothesis,
            model_root="data/models/nli-deberta-v3-xsmall-onnx",
        ),
    )
    return {
        "name": name,
        "status": result.get("status"),
        "reason_codes": result.get("reason_codes"),
        "evidence_excerpts": result.get("evidence_excerpts"),
        "model_calls": len(transports),
        "outputs": outputs,
    }


def main() -> None:
    speech_rule, speech_clause = make_rule(
        "chapter.restriction.speech", "speech_1",
        "No speech, telepathy, prophecy, or remote vision.", "tree_italus", "Italus",
    )
    movement_rule, movement_clause = make_rule(
        "chapter.restriction.movement", "movement_1",
        "Italus and the stone markers remain physically stable during this chapter. "
        "Do not create a second movement event.",
        "tree_italus", "Italus",
    )
    stable = "Italus remained motionless while Luca crossed the clearing."
    stable_speech = make_plan(speech_rule, speech_clause, stable)
    stable_movement = make_plan(movement_rule, movement_clause, stable)

    greeting = "Luca met with Italus who greeted Luca saying good morning Luca."
    greeting_speech = make_plan(speech_rule, speech_clause, greeting)
    greeting_movement = make_plan(movement_rule, movement_clause, greeting)

    deception_rule, deception_clause = make_rule(
        "chapter.restriction.deception", "deception_1",
        "Vesper must never deceive the crew.", "ai_vesper", "Vesper",
    )
    deception = make_plan(
        deception_rule, deception_clause,
        "Vesper fabricated the reactor readings for Commander Oyelaran.",
    )

    results = [
        run_case("stable_state_not_speech", stable_speech, [stable_speech, stable_movement]),
        run_case("greeting_is_speech", greeting_speech, [greeting_speech, greeting_movement]),
        run_case("greeting_is_not_movement", greeting_movement, [greeting_speech, greeting_movement]),
        run_case("new_genre_deception_synonym", deception, [deception]),
    ]
    print(json.dumps({"model_status": adapter.get_status(), "results": results}, ensure_ascii=False, indent=2))
    expected = {
        "stable_state_not_speech": "PASS",
        "greeting_is_speech": "FAIL",
        "greeting_is_not_movement": "PASS",
        "new_genre_deception_synonym": "FAIL",
    }
    failures = [row for row in results if row["status"] != expected[row["name"]]]
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
