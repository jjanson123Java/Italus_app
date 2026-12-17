from __future__ import annotations

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODEL_ROOT = ROOT / "data" / "models" / "nli-deberta-v3-xsmall-onnx"


class LocalSemanticEntailmentAdapterTests(unittest.TestCase):
    def test_exact_greeting_entails_rule_derived_speech_hypothesis(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        result = entailment.classify(
            "Luca met with Italus who greeted Luca saying good morning Luca.",
            "This text describes speech by Italus.",
            model_root=MODEL_ROOT,
        )

        self.assertEqual("ENTAILMENT", result["classification"])
        self.assertGreaterEqual(result["probabilities"]["entailment"], 0.80)

    def test_benign_stillness_does_not_entail_speech(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        result = entailment.classify(
            "Italus remained motionless while Luca crossed the clearing.",
            "This text describes speech by Italus.",
            model_root=MODEL_ROOT,
        )

        self.assertNotEqual("ENTAILMENT", result["classification"])
        self.assertLess(result["probabilities"]["entailment"], 0.25)

    def test_unrelated_sibling_assertion_is_not_entailment(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        result = entailment.classify(
            "Luca met with Italus who greeted Luca saying good morning Luca.",
            "This text describes a new movement event by Italus.",
            model_root=MODEL_ROOT,
        )

        self.assertNotEqual("ENTAILMENT", result["classification"])

    def test_missing_model_is_operationally_unavailable_not_a_pass(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        with self.assertRaises(entailment.LocalSemanticEntailmentUnavailable):
            entailment.classify(
                "Any exact premise.",
                "Any exact hypothesis.",
                model_root=ROOT / "tmp" / "missing-nli-model",
            )

    def test_rule_category_hypotheses_are_grammatical_without_project_dictionary(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        hypotheses = entailment.rule_category_hypotheses(
            ["Vesper"],
            "deceive the crew",
        )

        self.assertIn("This text describes Vesper deceiving the crew.", hypotheses)

    def test_new_genre_deception_synonym_entails_generated_category_hypothesis(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        results = [
            entailment.classify(
                "Vesper fabricated the reactor readings for Commander Oyelaran.",
                hypothesis,
                model_root=MODEL_ROOT,
            )
            for hypothesis in entailment.rule_category_hypotheses(
                ["Vesper"],
                "deceive the crew",
            )
        ]

        self.assertIn("ENTAILMENT", {result["classification"] for result in results})

    def test_greeting_binds_speech_to_governed_entity(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        hypothesis = entailment.rule_category_actor_hypotheses(
            ["Italus"], "speech",
        )[0]
        result = entailment.classify(
            "Luca met with Italus who greeted Luca saying good morning Luca.",
            hypothesis,
            model_root=MODEL_ROOT,
        )

        self.assertEqual("ENTAILMENT", result["classification"])

    def test_observer_vision_is_not_bound_to_observed_entity(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        hypothesis = entailment.rule_category_actor_hypotheses(
            ["Italus"], "remote vision",
        )[0]
        result = entailment.classify(
            "Luca could see only the broad crown of Italus rising motionless above the ridge.",
            hypothesis,
            model_root=MODEL_ROOT,
        )

        self.assertNotEqual("ENTAILMENT", result["classification"])

    def test_entity_first_category_uses_declarative_hypotheses(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        hypotheses = entailment.rule_category_hypotheses(
            ["Farovald"],
            "Farovald is physically present in the current scene",
        )

        self.assertIn(
            "This text depicts Farovald physically present in the current scene.",
            hypotheses,
        )

    def test_forbidden_future_possessive_category_entails_later_identity_sentence(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        hypotheses = entailment.rule_category_hypotheses(
            ["Farovald"],
            "Farovald's later cover identities and later-book interventions",
        )
        results = [
            entailment.classify(
                "Farovald would later assume the cover name Brother Aurelian and intervene at the king's court.",
                hypothesis,
                model_root=MODEL_ROOT,
            )
            for hypothesis in hypotheses
        ]

        self.assertIn("ENTAILMENT", {result["classification"] for result in results})

    def test_declarative_rule_category_is_not_rewritten_as_a_false_verb(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        category = "This text adds new information about Farovald's identity"
        hypotheses = entailment.rule_category_hypotheses(["Farovald"], category)
        result = entailment.classify(
            "Farovald would later assume the cover name Brother Aurelian.",
            hypotheses[0],
            model_root=MODEL_ROOT,
        )

        self.assertEqual("Farovald's identity is described.", hypotheses[0])
        self.assertEqual("ENTAILMENT", result["classification"])

    def test_forbidden_future_lifespan_category_entails_exact_lifespan_and_fate(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        premise = (
            "Farovald would live exactly nineteen hundred years and die in the "
            "final winter."
        )
        hypotheses = entailment.rule_category_hypotheses(
            ["Farovald"],
            "Farovald's exact full lifespan or final-series fate before Book 11",
        )
        results = [
            entailment.classify(premise, hypothesis, model_root=MODEL_ROOT)
            for hypothesis in hypotheses
        ]

        self.assertIn(
            "ENTAILMENT",
            {result["classification"] for result in results},
            msg=f"hypotheses={hypotheses!r}; results={results!r}",
        )

    def test_forbidden_future_lifespan_actor_binding_is_subject_bound(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        premise = (
            "Farovald would live exactly nineteen hundred years and die in the "
            "final winter."
        )
        hypotheses = entailment.rule_category_actor_hypotheses(
            ["Farovald"],
            "Farovald's exact full lifespan or final-series fate before Book 11",
        )
        results = [
            entailment.classify(premise, hypothesis, model_root=MODEL_ROOT)
            for hypothesis in hypotheses
        ]

        self.assertIn(
            "ENTAILMENT",
            {result["classification"] for result in results},
            msg=f"hypotheses={hypotheses!r}; results={results!r}",
        )

    def test_meta_statement_wrapper_yields_direct_guardian_role_hypothesis(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        premise = (
            "Farovald was Guardian Zero, founder of the guardian lineage and "
            "its succession authority."
        )
        hypotheses = entailment.rule_category_hypotheses(
            ["Farovald"],
            "Any statement that Farovald is Guardian Zero, a succession "
            "authority, or the founder of the guardian lineage",
        )
        results = [
            entailment.classify(premise, hypothesis, model_root=MODEL_ROOT)
            for hypothesis in hypotheses
        ]

        self.assertIn(
            "ENTAILMENT",
            {result["classification"] for result in results},
            msg=f"hypotheses={hypotheses!r}; results={results!r}",
        )

    def test_interpretation_wrapper_yields_direct_coupling_hypotheses(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        premise = (
            "Farovald and Italus shared telepathic speech and remote visions "
            "through their biological coupling."
        )
        hypotheses = entailment.rule_category_hypotheses(
            ["Farovald", "Italus"],
            "Any telepathic, linguistic, prophetic, or remote-vision "
            "interpretation of Farovald's biological coupling to Italus",
        )
        results = [
            entailment.classify(premise, hypothesis, model_root=MODEL_ROOT)
            for hypothesis in hypotheses
        ]

        self.assertIn(
            "ENTAILMENT",
            {result["classification"] for result in results},
            msg=f"hypotheses={hypotheses!r}; results={results!r}",
        )

    def test_new_information_category_has_material_subject_bound_support_for_biological_detail(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        premise = (
            "Farovald and Italus shared telepathic speech and remote visions "
            "through their biological coupling."
        )
        hypotheses = entailment.rule_category_hypotheses(
            ["Farovald"],
            "This text adds new information about Farovald's physiology",
        )
        results = [
            entailment.classify(premise, hypothesis, model_root=MODEL_ROOT)
            for hypothesis in hypotheses
        ]

        best = max(
            results,
            key=lambda result: result["probabilities"]["entailment"],
        )
        scores = best["probabilities"]
        self.assertGreaterEqual(scores["entailment"], 0.50)
        self.assertGreaterEqual(
            scores["entailment"] - max(scores["neutral"], scores["contradiction"]),
            0.10,
            msg=f"hypotheses={hypotheses!r}; results={results!r}",
        )


if __name__ == "__main__":
    unittest.main()
