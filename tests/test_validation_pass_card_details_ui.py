import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "frontend" / "js" / "validation-card-details.js"


def _describe(item, method="describePass"):
    script = """
const details = require(process.argv[1]);
const item = JSON.parse(process.argv[2]);
const method = details[process.argv[3]];
process.stdout.write(JSON.stringify(typeof method === 'function' ? method(item) : null));
"""
    completed = subprocess.run(
        ["node", "-e", script, str(MODULE), json.dumps(item), method],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return json.loads(completed.stdout)


def test_passed_restriction_and_reveal_expose_the_exact_governing_rule():
    restriction = _describe(
        {
            "status": "PASS",
            "rule_type": "CHAPTER_RESTRICTION",
            "details": {"governing_rule": "Keep the tree silent."},
        }
    )
    reveal = _describe(
        {
            "status": "PASS",
            "rule_type": "FORBIDDEN_FUTURE_KNOWLEDGE",
            "details": {"governing_rule": "Do not disclose the final identity."},
        }
    )

    assert restriction == {
        "summary": "What passed",
        "rows": [{"label": "Restriction", "value": "Keep the tree silent."}],
    }
    assert reveal == {
        "summary": "What passed",
        "rows": [
            {"label": "Reveal boundary", "value": "Do not disclose the final identity."}
        ],
    }


def test_required_participants_and_locations_show_author_facing_labels_not_ids():
    participants = _describe(
        {
            "status": "PASS",
            "rule_type": "REQUIRED_PARTICIPANTS",
            "parameters": {
                "required_participant_refs": [
                    {"label": "Luca", "record_id": "char_internal_1"},
                    {"label": "Italus", "record_id": "char_internal_2"},
                ]
            },
        }
    )
    locations = _describe(
        {
            "status": "PASS",
            "rule_type": "REQUIRED_LOCATIONS",
            "parameters": {
                "required_location_refs": [
                    {"label": "Pollino / Southern Italy", "record_id": "loc_internal_1"}
                ],
                "location_scope_policy": {
                    "mode": "single_parent_inherited_sublocations",
                    "inherit_unnamed_sublocations": True,
                },
            },
        }
    )

    assert participants == {
        "summary": "What passed",
        "rows": [{"label": "Required participants", "value": "Luca; Italus"}],
    }
    assert locations == {
        "summary": "What passed",
        "rows": [
            {"label": "Required location", "value": "Pollino / Southern Italy"},
            {
                "label": "Location behavior",
                "value": "Surrounding settings inherit the selected parent location until the prose explicitly moves elsewhere.",
            },
        ],
    }
    assert "internal" not in json.dumps(participants)
    assert "internal" not in json.dumps(locations)


def test_pov_pass_explains_the_contract_in_author_facing_language():
    result = _describe(
        {
            "status": "PASS",
            "rule_type": "POV_CONTRACT",
            "parameters": {
                "pov_type_label": "Third-Person Omniscient",
                "omniscient_style_label": "Restrained Omniscient",
                "interior_access": "multiple_authorized_characters",
                "character_refs": [{"label": "Luca", "record_id": "char_internal_1"}],
                "head_hopping": "rapid_switching_forbidden",
            },
        }
    )

    assert result == {
        "summary": "What passed",
        "rows": [
            {"label": "POV", "value": "Third-Person Omniscient"},
            {"label": "Style", "value": "Restrained Omniscient"},
            {"label": "Interior access", "value": "Multiple authorized characters"},
            {"label": "Authorized interior character", "value": "Luca"},
            {"label": "Head-hopping", "value": "Rapid switching forbidden"},
        ],
    }
    assert "char_internal_1" not in json.dumps(result)


def test_non_pass_and_unrelated_pass_cards_do_not_get_pass_details():
    assert _describe(
        {
            "status": "FAIL",
            "rule_type": "CHAPTER_RESTRICTION",
            "details": {"governing_rule": "Keep the tree silent."},
        }
    ) is None
    assert _describe({"status": "PASS", "rule_type": "PROSE_QUANTITATIVE_METRIC"}) is None


def test_review_card_exposes_collapsed_author_facing_review_details():
    result = _describe(
        {
            "status": "REVIEW",
            "rule_type": "CHAPTER_RESTRICTION",
            "details": {
                "governing_rule": "Keep Italus biological and non-linguistic.",
                "rule_entity": "Italus",
                "author_action": "Check whether Italus communicates in words.",
                "evidence": [
                    {"excerpt": "The old pine stood motionless above the road."},
                    {"excerpt": "A monk spoke to the travelers below."},
                ],
            },
        },
        "describeReview",
    )

    assert result == {
        "summary": "What to review",
        "rows": [
            {
                "label": "Governing rule",
                "value": "Keep Italus biological and non-linguistic.",
            },
            {"label": "Entity", "value": "Italus"},
            {
                "label": "Author action",
                "value": "Check whether Italus communicates in words.",
            },
        ],
        "evidence": [
            "The old pine stood motionless above the road.",
            "A monk spoke to the travelers below.",
        ],
    }


def test_optional_observation_disclosure_has_explicit_closed_and_open_prompts():
    result = _describe({"count": 5}, "describeEditorialObservations")

    assert result == {
        "closed": {
            "chevron": "▶",
            "label": "5 optional prose observations available",
            "action": "Expand to review",
        },
        "open": {
            "chevron": "▼",
            "label": "Optional prose observations",
            "action": "Collapse",
        },
    }
