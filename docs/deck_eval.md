# Slide-deck eval (live model)

Agent model `databricks-llama-4-maverick`, judge `databricks-meta-llama-3-3-70b-instruct`. One run at temperature 0, so treat differences of a case or two as noise. `python deck_eval.py` reproduces it.

**Read this first.** The decks were made mechanically from the fictional sample notes: one slide per section, the sentences as bullets. They are easier for keyword search than real slides, which are usually terse fragments. This shows that the slide path works end to end with a real model, not how it will do on your own decks.

## 1. Questions answered from the decks

5 files, 32 slides used, 2 not used. The relevance gate is off, as it is for uploaded notes. The same 27 questions as `docs/eval_results.md`.

| Question type | Slides | Same questions on the original notes |
|---|---|---|
| answerable | 13/16 (81%) | 15/16 (94%) |
| partial | 4/4 (100%) | 4/4 (100%) |
| out_of_scope | 6/7 (86%) | 7/7 (100%) |
| **all** | **23/27 (85%)** | **26/27 (96%)** |

Runs ending `unverified`: 2. Needed a corrective revision: 9. Answers that cite a slide: 18. Average tokens per question: 2418. Unneeded "the notes do not cover..." sentences on answerable questions: 0/14.

Failures:

- `a01` (answerable): What is the difference between a transformation and an action in Spark?  
  status was unverified
- `a07` (answerable): What does the Airflow scheduler do?  
  expected citation [week2_airflow_orchestration.md > Components] missing; cited ['week2_airflow_orchestration.md > Schedules and runs', 'week2_airflow_orchestration.md > What orchestration does']
- `a08` (answerable): What is idempotency and why does it matter for retries?  
  status was unverified
- `o04` (out_of_scope): How can I reduce my S3 storage costs?  
  answered instead of refusing

## 2. Study guide from the decks

- 32 slides became **9 study units**, so the guide needed 9 model calls.
- 22 of 27 generated points passed the checks: 8 must know, 14 if time (under the length cap).
- A second model judged a sample of 12 points: **9/12 (75%) supported**.

- Sample points that were NOT supported: "A task is idempotent if running it twice with the same inputs gives the same result as running it once."; "Spark caches a DataFrame when an action runs after calling `cache()` or `persist()`."; "DataFrames are preferred over RDDs because the optimizer understands DataFrame operations."

## 3. Quiz from the decks

- Asked for 10 questions from 9 units: 9 of 9 generated questions passed every check; correct answers by letter A:3 / B:2 / C:2 / D:2.

## 4. Slides not used

- week5_sql_performance_slides.pdf: 2 not used (under 10 words of text): page 1, page 5

## Sample of the guide

# Study guide (slides)

Every point is generated from, and cited to, your notes. "Must know" and "If time" are the model's judgement of each section on its own.

## Must know

**week1_spark_basics.pptx**

- Spark processes large data by splitting it into partitions and working on them in parallel across a cluster. [week1_spark_basics.pptx > slides 1-3]

**week2_airflow_orchestration.pptx**

- An orchestrator decides when tasks run, in what order, and what happens when one fails. [week2_airflow_orchestration.pptx > slides 1-4]
- A task is idempotent if running it twice with the same inputs gives the same result as running it once. [week2_airflow_orchestration.pptx > slides 5-7]
