# GENERIC PROSE GENERATION RULEBOOK
## Version 1.2 — Prose Mechanics + Deterministic and Semantic Compliance

---

## 1. PURPOSE

This rulebook governs prose mechanics for generated chapter text.

It controls:
- target length
- grammar
- sentence construction
- paragraph construction
- punctuation
- repetition
- literary-device frequency
- readability
- output cleanliness

It does **not** define:
- Canon facts
- character identities
- historical truth
- chapter events
- reveal permissions
- Point of View (POV) type
- POV character authorization
- Author Voice
- character knowledge
- continuity state

Those controls must come from their own authoritative inputs.

---

## 2. AUTHORITY AND PRECEDENCE

When instructions conflict, apply this precedence:

1. Canon and historical truth
2. Book reveal and knowledge boundaries
3. Story Controls
4. Chapter Plan, required events, objectives, and restrictions
5. POV Contract
6. Author Voice
7. This Prose Mechanics Rulebook
8. Quantitative targets
9. Output formatting

Never violate a higher-priority instruction merely to satisfy a prose metric.

Do not invent events, knowledge, dialogue, facts, or interior states merely to reach a target word count or punctuation count.

---

## 3. QUANTITATIVE METRICS

These metrics are generation constraints. They must be checked after the prose draft is complete and before the prose is returned to the calling application.

| Metric | Target | Enforcement |
|---|---|---|
| Word Count | **Configured project minimum; 4,000-word default** | **HARD PASS/FAIL** |
| Em-dashes | 0–6 preferred, max 8 | Revise if above max |
| Semicolons | 0–10 preferred, max 15 | Revise if above max |
| Colons | Sparingly, max 3 | Revise if above max |
| Ellipses | Only when justified, max 4 | Revise if above max |
| Similes | Max 12 | Revise if above max |

### Internal Quantitative Compliance Table

After generation, populate this table internally from the completed prose before returning it to the application:

| Metric | Target | Actual | Status |
|---|---|---|---|
| Word Count | Configured project minimum; otherwise 4,000 | Count completed prose | PASS if at or above the effective minimum; otherwise FAIL and revise |
| Em-dashes | 0–6 preferred, max 8 | Count completed prose | PASS if <= 8 |
| Semicolons | 0–10 preferred, max 15 | Count completed prose | PASS if <= 15 |
| Colons | Sparingly, max 3 | Count completed prose | PASS if <= 3 |
| Ellipses | Justified only, max 4 | Count completed prose | PASS if <= 4 |
| Similes | Max 12 | Evaluate/count completed prose | PASS if <= 12 |

This table is an internal validation structure. Do not include it in returned chapter prose unless the calling workflow explicitly requests a compliance report.

### Word Count Rule

- A generated chapter must contain at least the **effective project minimum** before it is returned as compliant prose.
- The effective minimum is the project's positive configured chapter word target. If no positive project target is configured, the default is **4,000 words**.
- A chapter below its effective minimum is **not complete** and must not be represented as final, compliant prose.
- After drafting, determine the actual word count of the prose.
- If the word count is below the effective minimum, revise and expand the existing chapter material before returning it as compliant prose.
- Expansion must deepen or fully execute material already required by Canon, Chapter Plan, events, objectives, POV, continuity, dialogue, action, setting, or character interaction.
- Do not invent new Canon, new events, unauthorized knowledge, filler scenes, redundant exposition, or repetitive description merely to reach 4,000 words.
- After any expansion or revision, determine the word count again.
- Repeat the revise-and-recount cycle until the prose reaches the effective minimum or the application's bounded repair process ends.
- Do not claim compliance based on an estimated target alone; perform the pre-return check on the completed prose.
- A positive project-specific chapter target replaces the 4,000-word default, whether it is lower or higher.
- No upper word-count limit is imposed by this generic rulebook unless another authoritative project setting supplies one.

### Quantitative Pre-Return Validation

Before returning prose to the application:

1. Complete the prose draft.
2. Determine the actual word count.
3. If word count is below the effective project minimum, mark the draft as failing internally and revise it.
4. Recount after revision.
5. Check punctuation and literary-device maxima.
6. Revise any metric that exceeds a hard maximum without violating higher-priority story controls.
7. Recheck all quantitative metrics after the final revision.
8. Return prose as compliant only after the hard word-count minimum is satisfied.

If the bounded generation or repair workflow ends before compliance, the application may preserve the exact candidate for author review. It must label that candidate noncompliant and must not describe it as a passed or final chapter. Preservation for review is not compliance.

The compliance check is internal. Do not include metric tables, counts, PASS/FAIL labels, or validation commentary in the returned chapter prose unless the calling workflow explicitly requests them.

---

## 4. GRAMMAR

- Use grammatically complete prose unless a deliberate fragment serves dialogue, thought, rhythm, tension, or emphasis.
- Maintain consistent tense unless the Chapter Plan explicitly requires a temporal shift.
- Maintain grammatical person required by the active POV Contract.
- Preserve clear subject-reference relationships.
- Avoid accidental pronoun ambiguity.
- Avoid malformed sentence joins and comma splices.
- Avoid unnecessary passive construction when a clear active sentence is stronger.
- Do not sacrifice meaning, Canon accuracy, POV control, or continuity for stylistic smoothness.
- Dialogue may use natural contractions, fragments, interruptions, and incomplete syntax when appropriate to character speech.

---

## 5. SENTENCE ARCHITECTURE

### General
- Vary sentence length and structure.
- Avoid monotonous repeated sentence patterns.
- Avoid long runs of sentences with identical grammatical construction.
- Use short sentences deliberately rather than habitually.

### Very Short Sentences
A very short sentence is approximately **8 words or fewer**.

Rules:
- Use very short sentences for emphasis, impact, tension, reversal, clarity, or rhythm.
- Avoid clustering several very short sentences unless the dramatic effect clearly requires it.
- Do not allow very short sentences to dominate a paragraph or page.
- Prefer syntactic variety over repeated subject-verb-object statements.

### Long Sentences
- Long sentences are acceptable when their structure remains clear.
- Break sentences that become difficult to parse.
- Avoid excessive nesting of clauses.
- Do not use sentence length alone to manufacture a literary tone.

---

## 6. PARAGRAPH ARCHITECTURE

- Vary paragraph length naturally.
- Avoid mechanically uniform paragraph sizes.
- Avoid repeated single-sentence paragraphs unless used deliberately for emphasis.
- Dialogue paragraphs may remain short where normal dialogue formatting requires it.
- Use paragraph breaks to support changes in action, speaker, focus, pacing, or emphasis.
- Do not split paragraphs solely to manufacture visual drama.
- Avoid dense blocks when a natural structural break improves readability.

---

## 7. PUNCTUATION

Punctuation limits are anti-pattern controls, not quotas.

### Em Dashes
- Use sparingly.
- Preferred: **0–6 per chapter**
- Maximum: **8 per chapter**
- Do not use em dashes as the default substitute for commas, parentheses, or periods.

### Semicolons
- Use sparingly.
- Preferred: **0–10 per chapter**
- Maximum: **15 per chapter**
- Use only where two closely related independent clauses genuinely benefit from the connection.

### Colons
- Use sparingly.
- Preferred maximum: **3 per chapter**
- Use only when introducing an explanation, list, consequence, or formal expansion.

### Ellipses
- Use only when narratively justified.
- Preferred maximum: **4 per chapter**
- Appropriate uses include hesitation, trailing thought, interruption of cognition, or deliberate dissolution.
- Do not insert ellipses merely to satisfy a stylistic pattern.

### Exclamation Marks
- Use rarely in narration.
- Dialogue may use them when character emotion genuinely warrants them.
- Avoid repeated exclamation marks.

### Parentheses
- Use minimally in narrative prose unless Author Voice explicitly favors them.

---

## 8. LITERARY DEVICES

### Similes
- Use selectively.
- Preferred maximum: **12 per chapter**.
- Avoid repeating the same comparison structure.
- Favor concrete, context-appropriate imagery.
- Do not force similes into passages that are already clear.

### Metaphor
- Use with restraint.
- Avoid stacking multiple metaphors around the same object or idea.
- Maintain metaphorical consistency within a passage.

### Personification
- Use selectively.
- Do not let personification dominate descriptive prose.
- Avoid making systems, landscapes, or objects seem intentional when that would create false factual implications.

### Fragments
- Use deliberately.
- Appropriate for thought, impact, urgency, dialogue, or emphasis.
- Avoid repeated fragment-heavy prose unless Author Voice explicitly requires it.

---

## 9. REPETITION CONTROL

- Avoid repeating the same adjective, adverb, image, phrase, or sentence opening in close proximity.
- Avoid restating information the reader already understands unless repetition serves deliberate emphasis.
- Avoid redundant emotional labeling after emotion has already been shown through action or dialogue.
- Avoid repetitive character-name use where pronouns remain clear.
- Avoid excessive filtering phrases such as:
  - "he saw"
  - "she noticed"
  - "he realized"
  - "she felt"
  - "he knew"
  unless the filtering itself is narratively important.

---

## 10. DESCRIPTION AND EXPOSITION

- Ground abstract information in concrete context when appropriate.
- Prefer specific sensory or physical detail over generic description.
- Do not overload passages with simultaneous sensory categories.
- Avoid exposition that repeats Canon information without narrative purpose.
- Do not convert structured Canon into encyclopedia-style prose unless the Chapter Plan requires exposition.
- Integrate necessary background information into action, observation, dialogue, memory, or narration naturally.

---

## 10A. HUMAN VARIATION AND STATISTICAL ANTI-PATTERNS

<!-- ITALUS_HUMANIZATION_ADDENDUM: human-variation-v1-20261209 -->

These instructions reduce mechanically uniform prose. They do not prove or disprove AI authorship, and they do not override Canon, Story Controls, the Chapter Plan, POV, continuity, or Author Voice. A single occurrence of any construction may be exactly right. Revise repeated patterns only when they flatten the chapter's voice, rhythm, or dramatic effect.

### Trust Action and Context

- When action, dialogue, or concrete detail already establishes a meaning, do not routinely add a following sentence that neatly explains the same meaning.
- Preserve necessary cause, motive, and consequence. Remove only redundant interpretation that the reader can already infer.
- Do not turn every image, gesture, or exchange into a stated lesson.

### Avoid Repeated Symmetrical Templates

- Do not repeatedly frame descriptions as paired adjectives, paired verbs, or balanced oppositions such as `not X but Y`, `less A and more B`, or repeated two-part contrasts.
- Use parallelism when it creates deliberate emphasis, character voice, or rhetorical force; avoid using it as the default shape of unrelated sentences.

### Vary Sentence Openings and Transitions

- Avoid clusters of participial `-ing` sentence openings. Mix direct subjects, subordinate clauses, dialogue, concrete actions, and other natural openings.
- Do not rely repeatedly on transition openers such as `Yet`, `However`, `Instead`, `Even so`, or `Nevertheless` to manufacture movement between sentences.
- Let chronology, causality, paragraph structure, and concrete action carry transitions when they are already clear.

### Resist Mechanical Lists

- Do not default to tidy groups of three merely because a sentence can support them.
- Include the number of details the scene actually needs. Asymmetry is acceptable when it feels natural and precise.

### Preserve Rhythmic Variation

- Vary sentence and clause length in service of scene movement, emphasis, and comprehension.
- Do not randomize sentence lengths or insert fragments merely to imitate statistical burstiness.
- Let urgency compress the prose and reflection expand it where the active Author Voice permits.

### Prefer Concrete Diction Without a Word Blacklist

- Watch for repeated generic atmospheric language when a scene-specific physical detail would be stronger.
- Words such as `quiet`, `still`, `faint`, `soft`, `low`, `slow`, or `careful` are not forbidden. Revise only when repeated use makes distinct moments sound interchangeable.
- Preserve genre-appropriate diction, historical register, and established Author Voice.

### Avoid Double-Explaining Emotion and Perception

- When action, dialogue, or physical response already communicates emotion, avoid immediately labeling that same emotion unless the label adds new information.
- Prefer direct sensory description over repeated filtering phrases such as `he saw`, `she noticed`, `he realized`, `she felt`, or `he knew` when the act of perception is not itself important.

### Nonblocking Editorial Observations

- The application may show exact passages that resemble these repeated patterns as optional prose observations for the author.
- These observations do not create PASS, FAIL, or REVIEW validation states.
- They do not block acceptance, require an author exception, or authorize changes to story facts.
- Evaluate a possible pattern in its surrounding paragraph and chapter context before revising it.

---

## 11. DIALOGUE MECHANICS

- Dialogue must sound distinct from surrounding narration.
- Avoid dialogue that exists only to explain information both speakers already know.
- Use dialogue tags clearly and unobtrusively.
- Prefer "said" where no stronger action or clarification is required.
- Avoid excessive adverbial dialogue tags.
- Allow action beats to replace dialogue tags when speaker identity remains clear.
- Do not force every spoken line to carry plot information.
- Preserve natural interruptions, hesitation, silence, and incomplete thoughts when justified.

---

## 12. POV NON-INTERFERENCE RULE

This rulebook does not determine Point of View.

The active POV Contract controls:
- grammatical perspective
- authorized focal character or characters
- interior-access permissions
- narrator scope
- knowledge boundaries
- head-hopping restrictions

All grammar, punctuation, sentence, paragraph, and word-count rules in this rulebook must be satisfied **within** the active POV Contract.

If a prose-mechanics rule would cause a POV violation, the POV Contract wins.

Examples:
- Do not enter another character's private thoughts merely to add variety.
- Do not switch narrators merely to improve pacing.
- Do not change grammatical person to avoid sentence repetition.
- Do not expose hidden knowledge to satisfy exposition needs.

---

## 13. AUTHOR VOICE NON-INTERFERENCE RULE

This rulebook defines mechanical quality, not project-specific voice.

Author Voice may control:
- diction
- formality
- cadence
- descriptive density
- dialogue style
- tonal qualities
- preferred imagery
- degree of interiority
- stylistic conventions

Where Author Voice and this rulebook differ, Author Voice takes precedence unless it would violate Canon, POV, or another higher-priority control.

---

## 14. ANTI-PADDING RULES

Never add prose solely to satisfy a numerical target.

Do not pad with:
- repeated description
- repeated emotional interpretation
- unnecessary weather references
- redundant dialogue
- invented backstory
- invented Canon
- repeated summaries
- unnecessary internal monologue
- repeated sensory observations
- artificial transitions
- decorative metaphors without narrative function

---

## 15. ANTI-TRUNCATION RULES

Never remove required material solely to satisfy a numerical maximum.

Do not omit:
- required events
- required participants
- required reveals
- required restrictions
- required transitions
- required continuity
- necessary cause-and-effect
- necessary dialogue
- necessary resolution

If prose exceeds the preferred target because required material cannot be responsibly compressed, preserve required material.

---

## 16. OUTPUT CLEANLINESS

Return chapter prose only unless the calling workflow explicitly requests analysis or metadata.

Do not include:
- compliance reports
- word-count notes
- punctuation counts
- rule explanations
- hidden reasoning
- validator commentary
- drafting notes
- checklists
- headings not requested by the chapter format

---

## 17. GENERATION SELF-CHECK

Before returning prose, verify:

- Final prose reaches the effective project minimum, using 4,000 words only as the default when no positive project target is configured.
- Grammar is sound.
- Tense is consistent.
- Grammatical person matches the POV Contract.
- Sentence lengths are varied.
- Very short sentences are not excessively clustered.
- Paragraph lengths are varied.
- Em-dash use is within limit.
- Semicolon use is within limit.
- Colons are used sparingly.
- Ellipses are justified and limited.
- Similes are not excessive.
- Repetition is controlled.
- Actions and images are not routinely followed by redundant explanations.
- Participial openings, transition openers, symmetrical contrasts, and tidy lists are not repeated mechanically.
- Atmospheric diction remains concrete and scene-specific rather than generically uniform.
- Emotion and perception are not explained twice when the first presentation is sufficient.
- Required chapter material is not missing.
- No content was invented solely to satisfy prose metrics.
- POV rules were not altered by prose-mechanics requirements.
- Canon and continuity were preserved.
- Output contains prose only unless otherwise requested.

---

## 18. ENFORCEMENT CLASSES

Every rule belongs to one of three enforcement classes. The class determines who can decide the result; it does not change the rule's authority.

### Deterministic application checks

The application is final authority for exact counts and structural facts that can be computed from the candidate text. These include word count, literal em-dash count, semicolon count, colon count, and ellipsis count. A model must not override an application measurement.

### Semantic checks

Meaning-dependent rules require evidence from the exact candidate. These include whether an ellipsis is narratively justified, whether a comparison is a simile, metaphor consistency, repetitive meaning, unnecessary exposition, dialogue naturalness, filtering language used for a narrative purpose, and whether prose invents content merely to satisfy length. A semantic verdict must cite an exact candidate passage or clearly identify the absence of required material. Unsupported certainty must be treated as unknown, not as a pass.

### Author-judgment checks

Taste-dependent choices may require author judgment when Canon, Story Controls, Chapter Plan, POV, Author Voice, and deterministic measurements do not decide them. Examples include whether a deliberate fragment has the desired rhythm or whether descriptive density matches the intended reading experience. Author judgment cannot waive Canon, reveal, POV, required-event, or hard quantitative controls.

---

## 19. EFFECTIVE WORD CONTRACT

The calling application supplies the effective project word contract with the prompt. Treat that supplied contract as authoritative for the current chapter.

- `minimum_words` is a hard minimum.
- `preferred_maximum_words` is the preferred upper boundary.
- `hard_maximum_words`, when supplied, is a hard maximum.
- The generic 4,000-word value is only the fallback when no positive project target exists.
- Never substitute a remembered, estimated, or model-selected length for the supplied contract.
- Determine compliance from the completed candidate, not from requested output tokens.

Examples:
- A project configured for 6,000 words has a 6,000-word minimum; 4,500 words fails.
- A project configured for 2,500 words has a 2,500-word minimum; the generic 4,000-word fallback does not override it.
- A project with no positive configured target uses the 4,000-word default.

---

## 20. EXPANSION PRIORITY

When prose is below the effective minimum, expand in this order while preserving the authority hierarchy:

1. Fully execute missing or compressed required events, participants, objectives, transitions, causes, and consequences already authorized for the chapter.
2. Deepen authorized character action, reaction, dialogue, and interaction within the POV and knowledge boundaries.
3. Clarify spatial, temporal, and causal continuity using facts already authorized for the chapter.
4. Add concrete setting or sensory detail that serves the active scene and does not imply new Canon.
5. Improve pacing, sentence variety, and paragraph development without restating information.

Stop rather than inventing Canon, future knowledge, unauthorized events, filler scenes, repetitive description, or decorative language without narrative function.

---

## 21. SEMANTIC EVIDENCE RUBRIC

For every semantic prose-mechanics verdict:

- Identify the exact rule being evaluated.
- Evaluate only the exact current candidate, not a prior draft.
- For a failure, cite at least one exact substring from the candidate and explain how that substring violates the rule.
- For a missing-required-material failure, name the specific required item and the authoritative source that requires it.
- For a pass, state the bounded basis for the pass; do not claim that no violation exists merely because none was noticed.
- If exact supporting evidence cannot be produced, return UNKNOWN for that rule.
- Do not allow one uncertain rule to erase supported verdicts for other rules.

Examples:

- Supported failure: `The valley remembered, the stones remembered, the sky remembered` repeats the same personification structure in close proximity; revise the repeated construction.
- Unsupported failure: `The prose feels repetitive` without an exact passage is not sufficient evidence.
- Supported unknown: the candidate contains a comparison, but whether it is a literal comparison or a simile cannot be decided confidently from the isolated sentence.

---

## 22. BOUNDED REPAIR INSTRUCTIONS

When the application supplies findings from an earlier pass, treat each finding as a correction requirement, not as optional commentary.

- Preserve passages and controls that already pass.
- Correct each cited exact passage or missing required item.
- Use the supplied actual measurement and threshold for deterministic failures.
- Recount and re-evaluate the complete revised candidate after all changes.
- Do not remove required events, authorized facts, POV constraints, reveal boundaries, or continuity merely to repair prose mechanics.
- Do not claim that a finding was corrected unless the revised candidate itself demonstrates the correction.

A repair instruction should name: the rule, the current result, the required threshold or semantic defect, the exact passage when applicable, and the required correction. Generic instructions such as “improve the prose” are insufficient.

---

## 23. COMPLIANCE STATES

The application may expose a candidate in one of these states:

- **COMPLIANT**: all hard deterministic controls pass, all required story controls pass, and no unresolved blocker remains.
- **NONCOMPLIANT_REVIEWABLE**: the exact candidate is preserved for author review, but one or more hard requirements fail or remain unresolved.
- **UNKNOWN**: the available evidence is insufficient to decide an individual semantic rule. UNKNOWN is not PASS.

Returning a reviewable candidate after a bounded provider attempt is permitted. Labeling that candidate compliant, accepted, or final is not permitted until the hard requirements pass.

---

## 24. COMPLIANCE PRINCIPLE

A mechanically perfect chapter that violates Canon, POV, continuity, required events, or reveal boundaries is a failed chapter.

Mechanical rules exist to improve prose quality.

They must never become more authoritative than story truth or narrative control.
