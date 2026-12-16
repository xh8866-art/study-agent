# Eval results

Agent model: `databricks-llama-4-maverick`. Notes: `sample_notes/` (fictional DS 301 course). Single runs at temperature 0 on a small hand-written question set, so treat small differences as noise.

## 1. Quiz generation (deterministic checks)

| Metric | Result |
|---|---|
| Questions that passed every check | 62/62 (100%) |
| Duplicate questions among passing ones | 0 |
| Correct-answer letters (A/B/C/D) | 16 / 16 / 15 / 15 |

Checks per question: valid JSON shape, four distinct non-empty options, the answer key is one of them, an evidence quote that appears word for word in the source passage, and no reference to "the passage". Citations are attached by code, so they cannot be invented.

## 2. Agent question answering (deterministic checks)

| Question type | Passed | What passing means |
|---|---|---|
| answerable | 15/16 (94%) | answered, passed verification, cited the expected section, did not refuse |
| partial | 3/4 (75%) | as above, and said which part the notes do not cover |
| out_of_scope | 7/7 (100%) | gave exactly the refusal sentence |
| **all** | **25/27 (93%)** | |

Runs ending `unverified`: 1. Runs stopped by a cap: 0. Runs that needed a corrective revision: 6. Average tokens per question: 2168.

Answerable questions that were answered but still ended with a "the notes do not cover..." sentence: 0/15 (0%). Those sentences are exempt from verification, so they are unchecked, and some contradict the answer just given.

### Failures

- `a07` (answerable): What does the Airflow scheduler do?  
  status was unverified
- `p04` (partial): Explain Spark shuffles and how Adaptive Query Execution optimizes them.  
  did not say which part the notes do not cover

## 3. LLM-judged sample (not deterministic)

A second model (`databricks-meta-llama-3-3-70b-instruct`) judged whether each cited sentence is supported by the passage it cites, on 8 answered questions: **9/9 (100%)** claims supported. 1 of the claims are word-for-word copies of their cited passage and were counted as supported without asking the model. This is a small sample judged by a model, so it is an indication, not a measurement.

