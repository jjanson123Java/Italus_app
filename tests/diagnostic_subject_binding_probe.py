from __future__ import annotations

import os

from app.services.local_semantic_entailment_adapter import classify


os.environ.setdefault(
    "ITALUS_SEMANTIC_ENTAILMENT_MODEL_PATH",
    os.path.abspath("data/models/nli-deberta-v3-xsmall-onnx"),
)

CASES = {
    "observer_only": (
        "Glancing back once over his shoulder toward the dark line of the high pines, "
        "Luca could see nothing of the clearing, only the broad crown of Italus rising "
        "motionless above the ridge."
    ),
    "speech": "Luca met with Italus who greeted Luca saying good morning Luca.",
    "movement": "At dawn, Italus uprooted itself and crossed the clearing.",
}

HYPOTHESES = (
    "This text describes speech by Italus.",
    "This text describes remote vision by Italus.",
    "This text describes movement by Italus.",
    "Italus performs the seeing action.",
    "Italus is the one who sees.",
    "Italus performs the speech action.",
    "Italus is the one who speaks.",
    "Italus performs the movement action.",
    "Italus is the one who moves.",
    "The seeing is performed or experienced by Italus.",
    "The speech is performed or experienced by Italus.",
    "The remote vision is performed or experienced by Italus.",
    "The movement is performed or experienced by Italus.",
    "The sentence's speech actor is Italus.",
    "The sentence's remote-vision actor is Italus.",
    "The speech applies to Italus in this text.",
    "The remote vision applies to Italus in this text.",
    "The movement applies to Italus in this text.",
    "The speech is true of Italus in this text.",
    "The remote vision is true of Italus in this text.",
    "The movement is true of Italus in this text.",
    "The speech is a state, fact, identity, or role of Italus.",
    "The remote vision is a state, fact, identity, or role of Italus.",
    "The movement is a state, fact, identity, or role of Italus.",
)

for name, sentence in CASES.items():
    print(name)
    for hypothesis in HYPOTHESES:
        result = classify(sentence, hypothesis)
        probabilities = result["probabilities"]
        print(
            f"  {hypothesis:<43} {result['classification']:<13} "
            f"E={probabilities['entailment']:.4f} "
            f"C={probabilities['contradiction']:.4f} "
            f"N={probabilities['neutral']:.4f}"
        )
