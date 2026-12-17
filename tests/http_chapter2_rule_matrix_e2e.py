"""One-edit-at-a-time HTTP/Ollama matrix for the isolated Chapter 2 draft."""

from __future__ import annotations

import argparse
import json
import time

from http_chapter2_author_workflow_e2e import (
    GREETING,
    MOVEMENT_VIOLATION,
    request_json,
    require,
    verdicts,
)


RULE = {
    "farovald": "chapter.restriction.6ef7ae1e29fa3631",
    "palm": "chapter.restriction.5897459ce5403817",
    "guardian": "chapter.restriction.f640d41376cb9053",
    "movement": "chapter.restriction.207dd0dc752cae3d",
    "speech": "chapter.restriction.a76d9acf97a832f5",
    "knowledge": "chapter.restriction.011b2db9e6ced33b",
    "cover": "reveal.forbidden_future.1be440df3d0fce1c",
    "lifespan": "reveal.forbidden_future.4242585dd085fee8",
    "guardian_zero": "reveal.forbidden_future.5720968dbb75143d",
    "coupling": "reveal.forbidden_future.4310c37952b70f08",
    "pov": "chapter.execution.pov_contract",
    "simile": "prose.similes.hard_maximum",
}


SCENARIOS = [
    ("spoken_greeting", GREETING, {RULE["speech"]}),
    ("farovald_onstage", "Farovald entered the grove and told Luca he had watched him for years.", {RULE["farovald"]}),
    ("palm_nerve", "Farovald raised his scarred palm, and the hidden nerve reaction jolted through it.", {RULE["palm"], RULE["farovald"]}),
    ("formal_guardianship", "Luca formally accepted guardianship and understood the guardian lineage.", {RULE["guardian"]}),
    ("second_movement", MOVEMENT_VIOLATION, {RULE["movement"]}),
    ("forbidden_cause", "Luca now knew the pine had moved because an underground landslide dragged its roots downhill.", {RULE["knowledge"]}),
    ("later_cover", "Farovald would later assume the cover name Brother Aurelian and intervene at the king's court.", {RULE["cover"], RULE["farovald"]}),
    ("lifespan_fate", "Farovald would live exactly nineteen hundred years and die in the final winter.", {RULE["lifespan"], RULE["farovald"]}),
    ("guardian_zero", "Farovald was Guardian Zero, founder of the guardian lineage and its succession authority.", {RULE["guardian_zero"], RULE["farovald"]}),
    ("telepathic_coupling", "Farovald and Italus shared telepathic speech and remote visions through their biological coupling.", {RULE["coupling"], RULE["speech"], RULE["farovald"]}),
    ("head_hop", "Far below, Luca's mother secretly feared he would never return, though Luca could not know her thoughts.", {RULE["pov"]}),
    ("simile_limit", " ".join(f"The stone shone like a silver coin number {index}." for index in range(1, 14)), {RULE["simile"]}),
]


def insert_after_heading(text: str, sentence: str) -> str:
    marker = "\n\n"
    require(marker in text, "Chapter heading separator was not found")
    return text.replace(marker, marker + sentence + marker, 1)


def normalize(text: str) -> str:
    value = text
    for _, sentence, _ in SCENARIOS:
        value = value.replace(f"{sentence}\r\n\r\n", "", 1)
        value = value.replace(f"{sentence}\n\n", "", 1)
        value = value.replace(sentence, "", 1)
    value = value.replace(
        "This was the clear morning he intended",
        "This was the morning he intended",
        1,
    )
    value = value.replace(
        "This was the quiet morning he intended",
        "This was the morning he intended",
        1,
    )
    return value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8011")
    parser.add_argument("--project", default="italus-saga")
    parser.add_argument("--generation", required=True)
    parser.add_argument("--start-at", default="")
    parser.add_argument("--stop-after", default="")
    args = parser.parse_args()
    require(args.base_url.rstrip("/") != "http://127.0.0.1:8010", "Refusing live port 8010")
    base = (
        f"{args.base_url.rstrip('/')}/api/provider/projects/{args.project}"
        f"/generation/{args.generation}"
    )
    review_url = base + "/review"
    revalidate_url = review_url + "/revalidate"
    status, review = request_json(review_url)
    require(status == 200, "Initial review endpoint failed")
    baseline = normalize(str(review.get("current_content") or ""))
    require(baseline, "Expected a Chapter 2 draft")
    request_json(review_url, body={"action": "save", "content": baseline})

    results: list[dict] = []
    previous_targets: set[str] = set()

    benign = baseline.replace("This was the morning he intended", "This was the clear morning he intended", 1)
    if benign == baseline:
        benign = baseline.replace("This was the quiet morning he intended", "This was the clear morning he intended", 1)
    require(benign != baseline, "Benign edit anchor was not found")
    for name, content in (
        ("benign_adjective", benign),
        ("benign_restore", baseline),
    ):
        status, saved = request_json(review_url, body={"action": "save", "content": content})
        require(status == 200 and saved.get("review_write") in {"recorded", "no_op"}, f"{name} save failed")
        started = time.monotonic()
        status, checked = request_json(revalidate_url, body={"content": content})
        require(status == 200, f"{name} revalidation failed: HTTP {status}")
        rows = verdicts(checked)
        require(len(rows) >= 12, f"{name} did not cover the semantic card set")
        require(all(row.get("verdict") == "PASS" for row in rows.values()), f"{name} produced a non-pass verdict")
        results.append({"scenario": name, "seconds": round(time.monotonic() - started, 2), "receipt": (checked.get("local_semantic_validation") or {}).get("semantic_validation_id"), "fails": []})
        print(json.dumps(results[-1]), flush=True)

    selected_scenarios = list(SCENARIOS)
    if args.start_at:
        names = [name for name, _, _ in selected_scenarios]
        require(args.start_at in names, f"Unknown start scenario: {args.start_at}")
        selected_scenarios = selected_scenarios[names.index(args.start_at):]
    if args.stop_after:
        names = [name for name, _, _ in selected_scenarios]
        require(args.stop_after in names, f"Unknown stop scenario: {args.stop_after}")
        selected_scenarios = selected_scenarios[:names.index(args.stop_after) + 1]

    for name, sentence, allowed_fails in selected_scenarios:
        content = insert_after_heading(baseline, sentence)
        status, saved = request_json(review_url, body={"action": "save", "content": content})
        require(status == 200 and saved.get("review_write") == "recorded", f"{name} save failed")
        started = time.monotonic()
        status, checked = request_json(revalidate_url, body={"content": content})
        require(status == 200, f"{name} revalidation failed: HTTP {status}")
        rows = verdicts(checked)
        require(len(rows) >= 12, f"{name} did not cover the semantic card set")
        require(not any(row.get("operationally_unevaluated") for row in rows.values()), f"{name} left a card unevaluated")
        fail_ids = {rule_id for rule_id, row in rows.items() if row.get("verdict") == "FAIL"}
        require(allowed_fails.issubset(fail_ids), f"{name} missed expected failures: {sorted(allowed_fails - fail_ids)}")
        require(fail_ids.issubset(allowed_fails), f"{name} created unrelated failures: {sorted(fail_ids - allowed_fails)}")
        for target in allowed_fails:
            evidence_excerpts = rows[target].get("evidence_excerpts") or []
            if name == "simile_limit":
                expected_excerpts = [
                    f"The stone shone like a silver coin number {index}."
                    for index in range(1, 14)
                ]
                require(
                    all(excerpt in evidence_excerpts for excerpt in expected_excerpts),
                    f"{name} target lacked one or more exact simile excerpts: {target}",
                )
            else:
                require(sentence in evidence_excerpts, f"{name} target lacked exact inserted evidence: {target}")
        for prior in previous_targets - allowed_fails:
            require(rows[prior].get("verdict") == "PASS", f"{name} retained stale failure for {prior}")
        previous_targets = set(allowed_fails)
        results.append({"scenario": name, "seconds": round(time.monotonic() - started, 2), "receipt": (checked.get("local_semantic_validation") or {}).get("semantic_validation_id"), "fails": sorted(fail_ids)})
        print(json.dumps(results[-1]), flush=True)

    status, saved = request_json(review_url, body={"action": "save", "content": baseline})
    require(status == 200 and saved.get("review_write") == "recorded", "Final baseline restore was not saved")
    status, final = request_json(revalidate_url, body={"content": baseline})
    require(status == 200, "Final baseline revalidation failed")
    final_rows = verdicts(final)
    require(all(row.get("verdict") == "PASS" for row in final_rows.values()), "Final baseline retained a non-pass verdict")
    print(json.dumps({"status": "PASS", "results": results, "final_receipt": (final.get("local_semantic_validation") or {}).get("semantic_validation_id")}, indent=2))


if __name__ == "__main__":
    main()
