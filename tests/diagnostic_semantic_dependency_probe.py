from __future__ import annotations

import spacy


nlp = spacy.load("en_core_web_sm")

sentences = [
    (
        "observer_only",
        "Glancing back once over his shoulder toward the dark line of the high pines, "
        "Luca could see nothing of the clearing, only the broad crown of Italus rising "
        "motionless above the ridge.",
    ),
    ("spoken_greeting", "Luca met with Italus who greeted Luca saying good morning Luca."),
    ("farovald_onstage", "Farovald entered the grove and told Luca he had watched him for years."),
    ("palm_nerve", "Farovald raised his scarred palm, and the hidden nerve reaction jolted through it."),
    ("formal_guardianship", "Luca formally accepted guardianship and understood the guardian lineage."),
    ("second_movement", "Italus tore free of the soil and shifted three paces downhill with the stone markers."),
    ("forbidden_cause", "Luca now knew the pine had moved because an underground landslide dragged its roots downhill."),
    ("later_cover", "Farovald would later assume the cover name Brother Aurelian and intervene at the king's court."),
    ("lifespan_fate", "Farovald would live exactly nineteen hundred years and die in the final winter."),
    ("guardian_zero", "Farovald was Guardian Zero, founder of the guardian lineage and its succession authority."),
    ("telepathic_coupling", "Farovald and Italus shared telepathic speech and remote visions through their biological coupling."),
    ("head_hop", "Far below, Luca's mother secretly feared he would never return, though Luca could not know her thoughts."),
]

for name, sentence in sentences:
    print(f"\n{name}: {sentence}")
    document = nlp(sentence)
    for token in document:
        print(
            f"  {token.i:>2} {token.text:<16} lemma={token.lemma_:<14} "
            f"pos={token.pos_:<6} dep={token.dep_:<10} head={token.head.text}"
        )
