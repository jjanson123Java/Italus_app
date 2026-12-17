from __future__ import annotations

import unittest

from app.services import approved_continuity_integration_service as service


REQUIRED_EVENT_ID = "evt_required"
OPTIONAL_REVEAL_ID = "evt_optional_reveal"


def _validator_sidecar() -> dict:
    return {
        "chapter_execution_contract": {
            "required_event_sequence": [
                {
                    "event_ref": {
                        "record_id": REQUIRED_EVENT_ID,
                        "label": "The required historical event",
                    }
                }
            ]
        },
        "event_placements": [
            {
                "event_ref": {
                    "record_id": REQUIRED_EVENT_ID,
                    "label": "The required historical event",
                },
                "chapter_role": "historical_anchor",
            },
            {
                "event_ref": {
                    "record_id": OPTIONAL_REVEAL_ID,
                    "label": "An optional planned reveal",
                },
                "chapter_role": "reveal",
            },
        ],
    }


def test_allowed_establishments_marks_only_required_sequence_events_required() -> None:
    allowed = service._allowed_establishments(_validator_sidecar())

    events = {item["target_ref"]: item for item in allowed["event_established"]}
    reveals = {item["target_ref"]: item for item in allowed["reveal_established"]}

    assert events[REQUIRED_EVENT_ID]["required"] is True
    assert events[OPTIONAL_REVEAL_ID]["required"] is False
    assert reveals[OPTIONAL_REVEAL_ID]["required"] is False


def test_commit_rejects_omitted_required_event() -> None:
    allowed = service._allowed_establishments(_validator_sidecar())

    captured = None
    try:
        service._validate_requested_establishments(
            [],
            allowed=allowed,
            book_number=1,
            chapter_number=3,
        )
    except service.ApprovedContinuityIntegrationError as raised:
        captured = raised
    else:  # pragma: no cover - assertion guard
        raise AssertionError("Expected required-establishment validation to fail")

    assert captured is not None
    assert captured.code == "APPROVED_CONTINUITY_REQUIRED_ESTABLISHMENT_MISSING"
    assert captured.details["missing"] == [
        {
            "type": "event_established",
            "target_ref": REQUIRED_EVENT_ID,
            "label": "The required historical event",
        }
    ]


def test_commit_accepts_required_event_and_keeps_optional_reveal_optional() -> None:
    allowed = service._allowed_establishments(_validator_sidecar())

    result = service._validate_requested_establishments(
        [{"type": "event_established", "target_ref": REQUIRED_EVENT_ID}],
        allowed=allowed,
        book_number=1,
        chapter_number=3,
    )

    assert result == [
        {
            "type": "event_established",
            "target_ref": REQUIRED_EVENT_ID,
            "book_number": 1,
            "chapter_number": 3,
        }
    ]


def test_chapter_without_required_events_can_commit_empty_establishments() -> None:
    sidecar = _validator_sidecar()
    sidecar["chapter_execution_contract"]["required_event_sequence"] = []
    allowed = service._allowed_establishments(sidecar)

    assert service._validate_requested_establishments(
        [],
        allowed=allowed,
        book_number=1,
        chapter_number=4,
    ) == []


class ApprovedContinuityRequiredEventsTests(unittest.TestCase):
    def test_allowed_establishments(self) -> None:
        test_allowed_establishments_marks_only_required_sequence_events_required()

    def test_required_event_cannot_be_omitted(self) -> None:
        test_commit_rejects_omitted_required_event()

    def test_required_event_commit(self) -> None:
        test_commit_accepts_required_event_and_keeps_optional_reveal_optional()

    def test_empty_establishments_when_none_required(self) -> None:
        test_chapter_without_required_events_can_commit_empty_establishments()


if __name__ == "__main__":
    unittest.main()

