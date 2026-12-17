from __future__ import annotations

import json
import unittest

from app.services import progressive_beat_generation_service as progressive
from app.services import prose_rulebook_service
from app.services import generation_service
from app import prompt_builder


def _words(prefix: str, count: int) -> str:
    return " ".join(f"{prefix}{index}" for index in range(count)) + "."


def _hard_metrics(minimum: int = 4000) -> dict[str, object]:
    metrics = {
        name: dict(contract)
        for name, contract in prose_rulebook_service.QUANTITATIVE_METRICS.items()
        if name in prose_rulebook_service.DETERMINISTIC_METRICS
    }
    metrics["word_count"] = {"minimum": minimum}
    return metrics


class ProgressiveBeatPlanTests(unittest.TestCase):
    def test_plan_reserves_a_closing_beat_and_distributes_the_provider_target(self) -> None:
        task = {
            "generation_kickoff": "Open with Luca redirecting the flock.",
            "chapter_objective": "Luca turns the grazing circuit into a credible detour.",
            "required_event_sequence": [{"event": {"label": "Roadside news"}}],
            "authorized_expansion_surfaces": ["Use Luca.", "Use Calabria uplands."],
        }

        plan = progressive.build_progressive_beat_plan(
            task,
            minimum_words=4000,
            drafting_target_words=4800,
            beat_count=6,
        )

        self.assertEqual(len(plan["beats"]), 6)
        self.assertEqual(plan["beats"][0]["role"], "opening")
        self.assertEqual(plan["beats"][-1]["role"], "closing")
        self.assertEqual(
            sum(beat["budget_words"] for beat in plan["beats"]),
            4800,
        )
        self.assertEqual(plan["minimum_words"], 4000)
        self.assertLess(plan["pre_closing_floor_words"], 4000)
        self.assertGreaterEqual(
            plan["pre_closing_floor_words"] + plan["beats"][-1]["budget_words"],
            4000,
        )
        self.assertIn("Roadside news", json.dumps(plan, ensure_ascii=False))

    def test_plan_rejects_missing_kickoff_or_objective(self) -> None:
        with self.assertRaisesRegex(progressive.ProgressiveBeatGenerationError, "kickoff"):
            progressive.build_progressive_beat_plan(
                {"chapter_objective": "Advance the flock detour."},
                minimum_words=4000,
                drafting_target_words=4800,
            )


class ProgressiveBeatExecutionTests(unittest.TestCase):
    def _base_prompt(self) -> str:
        return json.dumps(
            {
                "schema_version": "test",
                "reference_context": {
                    "chapter_knowledge": {
                        "prior_ending_context": "Chapter 3 ends with Luca returning to the flock.",
                        "provider_safe_constraints": [
                            "Do not reveal the protected identity.",
                        ],
                    }
                },
                "style_context": {"author_voice": "restrained"},
                "generation_task": {
                    "task": "draft_chapter_prose",
                    "generation_kickoff": "Open with Luca redirecting the flock.",
                    "chapter_objective": "Luca turns the grazing circuit into a credible detour.",
                    "required_event_sequence": [],
                    "required_participants": [{"label": "Luca"}],
                    "required_locations": [{"label": "Calabria uplands"}],
                    "pov_contract": {"pov_type": "third_person_omniscient"},
                    "authorized_expansion_surfaces": [
                        "Luca redirects the flock.",
                        "Use Calabria uplands.",
                    ],
                    "target_words": 4800,
                    "word_count_contract": {
                        "minimum_words": 4800,
                        "drafting_target_words": 4800,
                    },
                },
            },
            ensure_ascii=False,
        )

    def test_execution_only_appends_and_never_requests_a_full_chapter_rewrite(self) -> None:
        outputs = [_words(f"beat{number}_", 800) for number in range(1, 7)]
        calls: list[dict[str, object]] = []

        def executor(**kwargs):
            calls.append(dict(kwargs))
            return {
                "output_text": outputs[len(calls) - 1],
                "stop_reason": "end_turn",
                "provider_status": "completed",
                "provider_request_id": f"request-{len(calls)}",
                "usage": {"actual_input_tokens": 100, "actual_output_tokens": 100},
            }

        result = progressive.execute_progressive_beats(
            executor=executor,
            provider_id="test-provider",
            model_id="test-model",
            system_text="Obey all current chapter authority.",
            composition_prompt_text=self._base_prompt(),
            max_output_tokens=3000,
            api_key="test",
            timeout_seconds=30,
            minimum_words=4000,
            drafting_target_words=4800,
            hard_prose_metrics=_hard_metrics(),
        )

        self.assertEqual(len(calls), 6)
        self.assertEqual(result["final_word_count"], 4800)
        self.assertTrue(result["quality_gate"]["passed"])
        self.assertEqual(result["final_text"], "\n\n".join(outputs))
        self.assertEqual(result["final_result"]["output_text"], result["final_text"])
        self.assertEqual(result["final_result"]["provider_request_id"], "request-6")
        for index, call in enumerate(calls):
            prompt = str(call["prompt_text"])
            self.assertIn("Do not recap", prompt)
            self.assertIn("Do not reveal the protected identity", prompt)
            self.assertIn("third_person_omniscient", prompt)
            self.assertNotIn("rewrite the complete chapter", prompt.casefold())
            if index:
                self.assertIn(outputs[index - 1], prompt)
        self.assertIn('"role":"closing"', str(calls[-1]["prompt_text"]))

    def test_short_section_gets_one_continuation_then_shortage_moves_forward(self) -> None:
        outputs = [
            _words("opening_", 300),
            _words("opening_continued_", 300),
            _words("beat2_", 900),
            _words("beat3_", 900),
            _words("beat4_", 900),
            _words("beat5_", 900),
            _words("closing_", 800),
        ]
        calls: list[dict[str, object]] = []

        def executor(**kwargs):
            calls.append(dict(kwargs))
            return {
                "output_text": outputs[len(calls) - 1],
                "stop_reason": "end_turn",
                "provider_status": "completed",
                "usage": {},
            }

        result = progressive.execute_progressive_beats(
            executor=executor,
            provider_id="test-provider",
            model_id="test-model",
            system_text="Obey authority.",
            composition_prompt_text=self._base_prompt(),
            max_output_tokens=3000,
            api_key="test",
            timeout_seconds=30,
            minimum_words=4000,
            drafting_target_words=4800,
            hard_prose_metrics=_hard_metrics(),
        )

        self.assertEqual(len(calls), 7)
        self.assertIn("Continue directly from your last sentence", str(calls[1]["prompt_text"]))
        self.assertEqual(result["continuation_call_count"], 1)
        self.assertGreaterEqual(result["final_word_count"], 4000)

    def test_closing_is_not_requested_below_the_preclosing_floor(self) -> None:
        outputs = [_words(f"short{number}_", 150) for number in range(8)]
        calls: list[dict[str, object]] = []

        def executor(**kwargs):
            calls.append(dict(kwargs))
            return {
                "output_text": outputs[len(calls) - 1],
                "stop_reason": "end_turn",
                "provider_status": "completed",
                "usage": {},
            }

        with self.assertRaisesRegex(
            progressive.ProgressiveBeatGenerationError,
            "pre-closing floor",
        ):
            progressive.execute_progressive_beats(
                executor=executor,
                provider_id="test-provider",
                model_id="test-model",
                system_text="Obey authority.",
                composition_prompt_text=self._base_prompt(),
                max_output_tokens=3000,
                api_key="test",
                timeout_seconds=30,
                minimum_words=4000,
                drafting_target_words=4800,
                hard_prose_metrics=_hard_metrics(),
            )

        self.assertFalse(any('"role":"closing"' in str(call["prompt_text"]) for call in calls))

    def test_blocking_section_validation_stops_before_the_next_beat(self) -> None:
        calls: list[dict[str, object]] = []

        def executor(**kwargs):
            calls.append(dict(kwargs))
            return {
                "output_text": _words("section_", 800),
                "stop_reason": "end_turn",
                "provider_status": "completed",
                "usage": {},
            }

        def validator(text: str, beat: dict[str, object]) -> dict[str, object]:
            return {
                "passed": False,
                "blockers": [{"rule_id": "reveal.test", "message": "Reveal violation"}],
            }

        with self.assertRaisesRegex(progressive.ProgressiveBeatGenerationError, "Reveal violation"):
            progressive.execute_progressive_beats(
                executor=executor,
                provider_id="test-provider",
                model_id="test-model",
                system_text="Obey authority.",
                composition_prompt_text=self._base_prompt(),
                max_output_tokens=3000,
                api_key="test",
                timeout_seconds=30,
                minimum_words=4000,
                drafting_target_words=4800,
                hard_prose_metrics=_hard_metrics(),
                section_validator=validator,
            )

        self.assertEqual(len(calls), 1)

    def test_real_chapter_four_authority_survives_every_experimental_call(self) -> None:
        try:
            envelope = generation_service.build_generation_request_envelope(
                "italus-saga", book_number=1, chapter_number=4
            )
        except generation_service.GenerationRequestBuildError as exc:
            self.skipTest(
                "Retired progressive-beat fixture requires a generation-ready Chapter 4: "
                f"{exc}"
            )
        prompt = dict(envelope["prompt"])
        system_text = prompt_builder.provider_system_text(prompt)
        user_text = prompt_builder.provider_user_prompt_text(prompt)
        calls: list[dict[str, object]] = []

        def executor(**kwargs):
            calls.append(dict(kwargs))
            return {
                "output_text": _words(f"chapter4_beat{len(calls)}_", 800),
                "stop_reason": "end_turn",
                "provider_status": "completed",
                "provider_request_id": f"chapter4-request-{len(calls)}",
                "returned_model_id": "test-model",
                "usage": {},
            }

        target = dict(envelope["target_output"])
        result = progressive.execute_progressive_beats(
            executor=executor,
            provider_id="test-provider",
            model_id="test-model",
            system_text=system_text,
            composition_prompt_text=user_text,
            max_output_tokens=int(target["requested_output_token_ceiling"]),
            api_key="test",
            timeout_seconds=30,
            minimum_words=int(target["prose_rulebook_minimum_words"]),
            drafting_target_words=int(target["provider_drafting_target_words"]),
            hard_prose_metrics=dict(target["validation_hard_prose_metrics"]),
        )

        self.assertEqual(len(calls), 6)
        self.assertTrue(result["quality_gate"]["passed"])
        for call in calls:
            self.assertEqual(call["system_text"], system_text)
            payload = json.loads(str(call["prompt_text"]))
            task = payload["generation_task"]
            self.assertEqual(task["generation_kickoff"], (
                "Open with 'A detour for the flock' as an immediate scene. Luca walks a longer ordinary grazing\n"
                "circuit; he can reach the slope without repeatedly disappearing from home. Keep the opening in the\n"
                "active guardian's present experience and move into explanation only after a concrete action,\n"
                "observation, or interruption."
            ))
            self.assertIn("longer ordinary grazing circuit", task["chapter_objective"])
            self.assertEqual(task["required_participants"][0]["label"], "Luca")
            self.assertEqual(task["required_locations"][0]["label"], "Calabria uplands")
            self.assertEqual(task["pov_contract"]["pov_type"], "third_person_omniscient")
            self.assertIn("prior_ending_context", json.dumps(payload["reference_context"]))


if __name__ == "__main__":
    unittest.main()
