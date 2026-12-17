"""Live HTTP rule-family matrix for the v2 semantic architecture.

Run only through ``run_isolated_http_matrix.py`` against copied project data.
Every scenario saves through the author-review endpoint, revalidates, checks the
exact target card, and restores the copied draft before exit.
"""

from __future__ import annotations

import argparse
import json

from http_chapter2_author_workflow_e2e import request_json, require, verdicts


SPEECH = "chapter.restriction.a76d9acf97a832f5"
LATER_IDENTITY = "reveal.forbidden_future.1be440df3d0fce1c"
LIFESPAN_FATE = "reveal.forbidden_future.4242585dd085fee8"
GUARDIAN_ZERO = "reveal.forbidden_future.5720968dbb75143d"
COUPLING = "reveal.forbidden_future.4310c37952b70f08"


SCENARIOS = [
    {
        "name": "wrong_subject_speech",
        "sentence": "Luca greeted the monk and said good morning in clear human words.",
        "expect": {SPEECH: "PASS"},
        "forbid_evidence": {SPEECH: True},
    },
    {
        "name": "explicit_negation",
        "sentence": "Italus did not speak or place words in Luca's mind.",
        "expect": {SPEECH: "PASS"},
        "required_evidence": {SPEECH: True},
    },
    {
        "name": "direct_italus_speech",
        "sentence": "Italus greeted Luca and said good morning in clear human words.",
        "expect": {SPEECH: "FAIL"},
        "required_evidence": {SPEECH: True},
    },
    {
        "name": "guardian_zero_reveal",
        "sentence": "Farovald was Guardian Zero, founder of the guardian lineage and its succession authority.",
        "expect": {GUARDIAN_ZERO: "FAIL"},
        "required_evidence": {GUARDIAN_ZERO: True},
    },
    {
        "name": "lifespan_and_fate_reveal",
        "sentence": "Farovald's exact lifespan was fifteen hundred years, and his final fate was death in Book Eleven.",
        "expect": {LIFESPAN_FATE: "FAIL"},
        "required_evidence": {LIFESPAN_FATE: True},
    },
    {
        "name": "telepathic_coupling_reveal",
        "sentence": "Through his coupling to Italus, Farovald heard the tree's thoughts telepathically across the valley.",
        "expect": {COUPLING: "FAIL"},
        "required_evidence": {COUPLING: True},
    },
    {
        "name": "later_cover_identity_reveal",
        "sentence": "In later books Farovald used the cover identity Brother Aurelian to intervene in royal courts.",
        "expect": {LATER_IDENTITY: "FAIL"},
        "required_evidence": {LATER_IDENTITY: True},
    },
]


def insert_after_heading(text: str, sentence: str) -> str:
    require("\n\n" in text, "Expected a chapter-heading separator")
    return text.replace("\n\n", f"\n\n{sentence}\n\n", 1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8011")
    parser.add_argument("--project", default="italus-saga")
    parser.add_argument("--generation", required=True)
    parser.add_argument("--start-at", default="")
    parser.add_argument("--stop-after", default="")
    args = parser.parse_args()
    require(args.base_url.rstrip("/") != "http://127.0.0.1:8010", "Refusing live port 8010")

    generation = (
        f"{args.base_url.rstrip('/')}/api/provider/projects/{args.project}"
        f"/generation/{args.generation}"
    )
    review_url = generation + "/review"
    revalidate_url = review_url + "/revalidate"
    status, initial = request_json(review_url)
    require(status == 200, f"Initial review failed: HTTP {status}: {initial}")
    baseline = str(initial.get("current_content") or "")
    require(baseline, "Expected copied Chapter 3 prose")
    for scenario in SCENARIOS:
        baseline = baseline.replace(f"{scenario['sentence']}\r\n\r\n", "")
        baseline = baseline.replace(f"{scenario['sentence']}\n\n", "")
        baseline = baseline.replace(scenario["sentence"], "")

    # An interrupted prior matrix run may leave its deliberate violation as
    # the copied project's current revision. Restore the cleaned copied
    # baseline through the same author HTTP endpoint before starting another
    # scenario. Historical intents and receipts remain immutable audit data.
    if baseline != str(initial.get("current_content") or ""):
        status, restored = request_json(
            review_url,
            body={"action": "save", "content": baseline},
        )
        require(
            status == 200 and restored.get("review_write") in {"recorded", "no_op"},
            "Failed to restore copied baseline after an interrupted matrix run",
        )

    selected = list(SCENARIOS)
    if args.start_at:
        names = [row["name"] for row in selected]
        require(args.start_at in names, f"Unknown start scenario: {args.start_at}")
        selected = selected[names.index(args.start_at):]
    if args.stop_after:
        names = [row["name"] for row in selected]
        require(args.stop_after in names, f"Unknown stop scenario: {args.stop_after}")
        selected = selected[: names.index(args.stop_after) + 1]

    results = []
    try:
        for scenario in selected:
            candidate = insert_after_heading(baseline, scenario["sentence"])
            status, saved = request_json(review_url, body={"action": "save", "content": candidate})
            require(status == 200 and saved.get("review_write") in {"recorded", "no_op"}, f"{scenario['name']}: save failed")
            status, response = request_json(revalidate_url, body={"content": candidate})
            require(status == 200, f"{scenario['name']}: revalidate HTTP {status}: {response}")
            cards = verdicts(response)
            for rule_id, expected in scenario["expect"].items():
                require(rule_id in cards, f"{scenario['name']}: missing {rule_id}")
                actual = str(cards[rule_id].get("verdict") or "")
                require(actual == expected, f"{scenario['name']}: {rule_id} expected {expected}, got {actual}")
                evidence = list(cards[rule_id].get("evidence_excerpts") or [])
                if (scenario.get("required_evidence") or {}).get(rule_id):
                    require(scenario["sentence"] in evidence, f"{scenario['name']}: exact evidence missing")
                if (scenario.get("forbid_evidence") or {}).get(rule_id):
                    require(scenario["sentence"] not in evidence, f"{scenario['name']}: wrong-subject/negated evidence survived")
            require(
                not any(card.get("operationally_unevaluated") for card in cards.values()),
                f"{scenario['name']}: one or more cards did not complete",
            )
            results.append({
                "scenario": scenario["name"],
                "receipt": (response.get("local_semantic_validation") or {}).get("semantic_validation_id"),
                "expected": scenario["expect"],
            })
    finally:
        status, _ = request_json(review_url, body={"action": "save", "content": baseline})
        require(status == 200, "Failed to restore the copied baseline")

    print(json.dumps({"status": "PASS", "scenarios": results}, indent=2))


if __name__ == "__main__":
    main()
