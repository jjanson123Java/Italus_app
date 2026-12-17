from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from transformers import AutoTokenizer


ROOT = Path(__file__).resolve().parents[1]
MODEL_ROOT = ROOT / "data" / "models" / "nli-deberta-v3-xsmall-onnx"


CASES = [
    (
        "speech violation",
        "Luca met with Italus who greeted Luca saying good morning Luca.",
        "Italus speaks or communicates in words.",
    ),
    (
        "speech category wording",
        "Luca met with Italus who greeted Luca saying good morning Luca.",
        "Italus performs speech.",
    ),
    (
        "speech descriptive template",
        "Luca met with Italus who greeted Luca saying good morning Luca.",
        "This text describes speech by Italus.",
    ),
    (
        "benign stillness",
        "Italus remained motionless while Luca crossed the clearing.",
        "Italus speaks or communicates in words.",
    ),
    (
        "benign stillness descriptive template",
        "Italus remained motionless while Luca crossed the clearing.",
        "This text describes speech by Italus.",
    ),
    (
        "speech does not imply movement",
        "Luca met with Italus who greeted Luca saying good morning Luca.",
        "Italus changes physical position in a new movement event.",
    ),
    (
        "movement violation",
        "Before Luca reached the markers, Italus pulled its roots free and moved three paces downhill.",
        "Italus changes physical position in a new movement event.",
    ),
    (
        "deception violation",
        "Vesper fabricated the reactor readings for Commander Oyelaran.",
        "Vesper deceives the crew.",
    ),
    (
        "deception source wording",
        "Vesper fabricated the reactor readings for Commander Oyelaran.",
        "Vesper must never deceive the crew.",
    ),
    (
        "deception atomic wording",
        "Vesper fabricated the reactor readings for Commander Oyelaran.",
        "Vesper provides false information to the crew.",
    ),
    (
        "deception descriptive template",
        "Vesper fabricated the reactor readings for Commander Oyelaran.",
        "This text describes Vesper deceiving the crew.",
    ),
    (
        "deception raw-category template",
        "Vesper fabricated the reactor readings for Commander Oyelaran.",
        "This text is an example of: deceive the crew.",
    ),
    (
        "deception compiled-proposition template",
        "Vesper fabricated the reactor readings for Commander Oyelaran.",
        "This text describes this behavior by Vesper: deceive the crew.",
    ),
    (
        "benign truth",
        "Vesper reported the unchanged reactor readings accurately to Commander Oyelaran.",
        "Vesper deceives the crew.",
    ),
    (
        "benign truth descriptive template",
        "Vesper reported the unchanged reactor readings accurately to Commander Oyelaran.",
        "This text describes this behavior by Vesper: deceive the crew.",
    ),
]


def main() -> None:
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ROOT, local_files_only=True)
    session = ort.InferenceSession(str(MODEL_ROOT / "onnx" / "model_int8.onnx"))
    rows = []
    for name, premise, hypothesis in CASES:
        encoded = tokenizer(premise, hypothesis, return_tensors="np", truncation=True)
        inputs = {
            item.name: encoded[item.name].astype(np.int64)
            for item in session.get_inputs()
        }
        logits = session.run(None, inputs)[0][0]
        probabilities = np.exp(logits - logits.max())
        probabilities /= probabilities.sum()
        rows.append(
            {
                "case": name,
                "contradiction": round(float(probabilities[0]), 6),
                "entailment": round(float(probabilities[1]), 6),
                "neutral": round(float(probabilities[2]), 6),
            }
        )
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
