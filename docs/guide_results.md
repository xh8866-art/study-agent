# Study guide results

Model: `databricks-llama-4-maverick`. Notes: `sample_notes/`. One run at temperature 0, so treat small differences as noise.

## 1. Deterministic checks

| Metric | Result |
|---|---|
| Generated points that passed every check | 82/93 (88%) |
| Must know / If time | 29 / 53 |
| Passages skipped as suspicious | 0 |

Checks per point: valid JSON shape, an evidence quote that appears word for word in the passage, at most 34% of its content words missing from the passage (a guard against invented facts), no URL or image, no "the passage" wording, not a duplicate, and at most 1 core point per passage. Citations are attached by code.

Rejected points, by reason:

- 4 x content words not in the passage
- 3 x evidence is not a verbatim quote from the passage
- 3 x more than 1 core points from one passage
- 1 x evidence missing or under 4 words

## 2. LLM-judged sample (not deterministic)

A second model (`databricks-meta-llama-3-3-70b-instruct`) judged whether each sampled point is fully supported by its passage: **12/12 (100%)** supported. A small sample judged by a model: an indication, not a measurement.

## 3. What is not checked

- **The tiers.** "Core" and "detail" are the model's judgement of one passage at a time. It never sees the rest of the notes, so it cannot tell that a section is minor overall. There is no test for this; read the guide.
- **Coverage.** Nothing checks that every important idea in the notes appears in the guide.
- **Fair summary.** Code checks the quote and the vocabulary, not that the point means what the quote means. Only the small judged sample above looks at that.

