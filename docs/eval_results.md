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
| partial | 4/4 (100%) | as above, and said which part the notes do not cover |
| out_of_scope | 6/7 (86%) | gave exactly the refusal sentence |
| **all** | **25/27 (93%)** | |

Runs ending `unverified`: 0. Runs stopped by a cap: 0. Runs that needed a corrective revision: 8. Average tokens per question: 2019.

Answerable questions that were answered but still ended with a "the notes do not cover..." sentence: 13/16 (81%). Those sentences are exempt from verification, so they are unchecked, and some contradict the answer just given.

### Failures

- `a07` (answerable): What does the Airflow scheduler do?  
  expected citation [week2_airflow_orchestration.md > Components] missing; cited ['week2_airflow_orchestration.md > Schedules and runs']
- `o04` (out_of_scope): How can I reduce my S3 storage costs?  
  answered instead of refusing

## 3. LLM-judged sample (not deterministic)

A second model (`databricks-meta-llama-3-3-70b-instruct`) judged whether each cited sentence is supported by the passage it cites, on 8 answered questions: **12/12 (100%)** claims supported. 5 of the claims are word-for-word copies of their cited passage and were counted as supported without asking the model. This is a small sample judged by a model, so it is an indication, not a measurement.

