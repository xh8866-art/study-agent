# Study agent

Ask questions about your own lecture notes and get **cited** answers, a tiered study guide and a practice quiz. Every claim points to the section of your notes it came from, code checks that the citations are real, and when the notes do not say, the agent says so instead of guessing.

![Demo: a cited answer, a refusal, a study guide and a mixed quiz with scoring](docs/demo.gif)

The interface has a light and a dark theme (it follows your system), a pinned chat box, answers as cards with numbered source markers and each source listed once as a chip underneath, a home screen with note stats and example questions, a quiz progress bar, and a status badge on every answer (verified, not in your notes, not verified, withheld).

It is a learning project: a small agent built from scratch to practise grounding, evaluation and prompt-injection defence. The numbers below come from small tests on a fictional course, and the [limitations](#limitations) section says where it falls short.

## What it does

- **Ask**: answers only from your notes, with a citation like `[week2_airflow_orchestration.md > Idempotency]` on every factual sentence. If nothing in the notes answers, the reply is exactly `I can't find this in your notes.`
- **Study guide**: "Must know" and "If time" points for the whole notes or one topic, each cited.
- **Quiz**: pick the question type: multiple choice, select all that apply, short answer, or a mix. Every question comes with the word-for-word quote from your notes that proves the answer. Short answers are graded by a model, and the app says so.
- Reads Markdown, text, Word (`.docx`), PowerPoint (`.pptx`) and PDF files. See [slide decks](#slide-decks).

## Run it

You need Python (developed and tested on 3.13) and a free model account (see [Models](#models-and-cost)).

Run these in a terminal, one block at a time (not all pasted at once, because step 5 needs you to edit a file first).

1. Get the code:

```bash
git clone https://github.com/xh8866-art/study-agent
cd study-agent
```

2. Create an isolated environment. Use `python3` if `python` is not found. On Windows, activate with `.venv\Scripts\activate` instead of the second line.

```bash
python3 -m venv .venv
source .venv/bin/activate
```

3. Install the requirements (a few minutes):

```bash
pip install --no-cache-dir -r requirements.txt
```

4. Create your settings file:

```bash
cp .env.example .env
```

5. Open `.env` in a text editor and fill in your credentials (see [Models](#models-and-cost) for where to get them). The file starts with a dot, so Finder hides it: from the terminal use `open -e .env` on a Mac or `nano .env` anywhere. Save it.

6. Start the app:

```bash
streamlit run app.py
```


Streamlit prints a local address (usually `http://localhost:8501`) and opens it in your browser. It runs on your computer, only while the terminal is open. Pick **Sample notes** to try it on the included fictional course, or **My own notes** to upload your own files.

Optional command-line versions of each tool (run them with the virtual environment active and credentials in `.env`). They use the sample notes unless you add `--notes YOUR_FOLDER`, for example `python agent.py --notes sources "What is idempotency?"`. The `sources/` folder is git-ignored, so it is a safe place for your own notes.

```bash
python agent.py "What is idempotency?"
```
Asks one question and prints a cited answer, with a trace of what it searched.

```bash
python study_guide.py
```
Builds the whole-notes study guide and saves it to `docs/sample_study_guide.md`. With `--notes`, it prints the guide instead, so private notes never end up in a tracked file. Add `--out guide.md` to save it somewhere.

```bash
python study_guide.py "star schema"
```
Builds a guide for one topic, and refuses if the notes do not cover it.

```bash
python quiz.py
```
Writes a practice quiz to `docs/sample_quiz.md` (prints it instead with `--notes`, or saves it with `--out quiz.md`). An optional number sets the questions per section: `python quiz.py 1`. `--type` picks the kind of question: `single` (default), `multi` (select all that apply), `short` (short answer) or `mixed`. Anything but `single` is printed, or saved with `--out`, so it never overwrites the sample quiz.

```bash
python -m pytest
```
Runs the 441 tests. They use a scripted fake model, so they need no network or credentials, which makes this a quick way to check the install worked.

With the sample notes, the guide and quiz commands overwrite the sample files in `docs/`, so `git status` will show them as changed. The weak-match refusal is off for `--notes` folders, because its threshold was tuned on the sample notes.

### App or terminal?

Both use the same engine, so answers, citations, refusals, checks and safety defences behave the same. The app is the main experience; the terminal tools are a plainer version for scripting and one-off use.

| | Web app | Terminal commands |
|---|---|---|
| Asking | a conversation with history | one question per command |
| Quiz | take it and get scored; short answers are graded by a model | printed or saved with the answers listed; no scoring or grading |
| Your notes | upload files in the browser | `--notes FOLDER` |
| Bad files | checked for type, size (50 MB each) and readability; skipped with a message | an unreadable file is reported and skipped; no size or type check |
| Feedback | progress bars, withheld passages shown, a list of slides not used | plain text status and warnings, with the same list of what was not used |
| Output | on screen, guide downloadable | on screen, or a file with `--out` |

The two do not share notes: files uploaded in the app are not visible to the terminal, and the other way round.

### Models and cost

Everything goes through one file, `llm.py`, using the OpenAI-compatible protocol. The model name decides the provider: names starting with `gemini` go to Gemini, anything else to Databricks.

| Provider | Setup | Notes |
|---|---|---|
| **Databricks** (default) | A free Databricks Free Edition workspace. Put its URL and an access token in `.env` (`.env.example` shows where to create the token). | Runs open Llama models. This is what every result below was measured on. |
| **Gemini** | A free key from [Google AI Studio](https://aistudio.google.com/apikey) in `.env` as `GEMINI_API_KEY`. | The free tier allows about 20 requests a day per model: enough to try the app, not to run the evals or build a full guide. See [docs/providers.md](docs/providers.md). |

The project costs nothing to run. It makes no paid calls, and the model responses are cached on disk (`.cache/`) so repeated runs are free and repeatable.

## How it works

```mermaid
flowchart TD
    subgraph Ingest
        A["Notes: md, txt, docx, pdf"] --> B["Loader: strips HTML comments,<br/>zero-width chars, hidden Word text"]
        B --> C["Chunker: one citable chunk per section"]
        C --> D["SQLite FTS5 index (BM25)"]
    end
    subgraph Agent["Agent loop (step and token caps)"]
        Q["Question"] --> L["Model"]
        L -->|"search_notes tool call"| S["Search + relevance gate"]
        S --> X["Scanner quarantines<br/>instruction-like passages"]
        X --> F["Passages wrapped as untrusted data"]
        F --> L
        L -->|"draft answer"| V["Verifier: every sentence cited,<br/>citations real, quotes verbatim"]
        V -->|"fails once"| L
        V -->|"passes"| G["Output guard: no URLs, images<br/>or system-prompt leaks"]
        G --> O["Cited answer or refusal"]
    end
    D --> S
    O --> R["JSONL run log"]
```

The model never gets the last word on whether an answer is grounded. The things a prompt can ask for but cannot guarantee are checked by plain code:

1. **Retrieval first.** The agent must call `search_notes`. A relevance gate refuses when even the best match scores poorly.
2. **Verification.** Each factual sentence needs a citation, each citation must match a passage retrieved in this run, and long quotes must appear word for word. A failing answer gets one corrective retry and is then shown as `unverified` rather than passed off as fine.
3. **Coverage notes are policed.** Models like to end answers with "the notes do not cover other details". Those sentences are exempt from citation checks, so one is kept only if it names something from your question that the retrieved passages really lack.
4. **Study guide and quiz use the same recipe.** The model sees one section at a time and proposes points or questions with a quote; code attaches the citation and rejects anything whose quote is not in the section, or whose wording introduces facts the section does not contain.

## Slide decks

Lecture decks work, with some limits. `.pptx` files are read directly (titles, body text, tables, grouped shapes and **speaker notes**); a PDF export of a deck works too. Files up to 50 MB each.

- **Search and citations use single slides**, so a citation names one slide, like `[lecture.pptx > slide 14: Idempotency]`.
- **The study guide and quiz use groups of slides** (about 220 words each, labelled `slides 14-19`). One slide is too little to ask a fair question about, and a 150-slide deck would otherwise give 150 "must know" points. The guide is capped at 40 "must know" and 60 "if time" points, spread evenly across the deck, and says when it was cut.
- **Not everything is read.** Pictures and diagrams are not read (there is no OCR), hidden slides are left out, and slides or PDF pages with under 2 words of text are skipped, along with short filler slides ("Thank you", "Questions?", "Agenda", a bare page number). Markdown, Word and text sections need 4 words, because a shorter one is usually a heading with nothing under it. The app lists every slide it did not use, with the reason, in the sidebar.
- **Short slides cost something too.** Keeping a 7-word diagram slide like "Query flow: Parse → Optimize → Execute" makes it searchable, and it also gives the model a thin source to over-read: see the `p04` result under [Results](#results).
- Old `.ppt` files are not supported: in PowerPoint use Save As and pick `.pptx` or PDF.

An offline check on synthetic 150-slide decks is in [docs/slide_decks.md](docs/slide_decks.md) (`python scale_check.py` reproduces it). It covers loading, grouping, search and the size limit. It does **not** measure answer, guide or quiz quality on real slides, which has not been done.

A live check on decks built from the sample notes (`python deck_eval.py`, results in [docs/deck_eval.md](docs/deck_eval.md)) scored **25/27** on questions (23/27 in the first run, before short slides were kept, then 24/27 with a 4-word floor), against 25/27 on the original notes. It missed two: `a07` cited a related section instead of the one the test expected, and `o04` was answered when it should have been refused, because the weak-match filter is off for uploads. In that check 9 of 12 sampled study-guide points were judged supported (75%), and 8 of 9 quiz questions passed the code checks. The decks were machine-made from prose, so they are easier than real slides. Real course decks have not been measured. It was also tried by hand on one real 83-page lecture PDF (not included in this repo): the answers I checked, a 5-question quiz and a sample of study-guide points matched their cited pages, and the test found two bugs, now fixed (a PDF text quirk that hid a term from search, and topic guides that pulled in off-topic points). That is a handful of spot checks on one deck, not a measured accuracy.

## Results

All on the fictional sample notes, one run at temperature 0 with `databricks-llama-4-maverick`. Small test sets, so treat differences of a case or two as noise. Full tables and failures are in [docs](docs/).

| Check | Result | Detail |
|---|---|---|
| Question answering | **25/27** | answerable 15/16, partly answerable 3/4, not in the notes 7/7 ([eval_results.md](docs/eval_results.md)) |
| Answers judged supported by a second model | 9/9 claims | small sample, model-judged |
| Quiz questions passing every check | multiple choice 62/62 | correct answers spread 16/16/15/15 across A to D |
| Select-all and short-answer questions passing every check | 12/16 and 14/16 | one run on 16 sample passages; every rejection was a quote not found word for word in the notes |
| Study guide points passing every check | 82/93 | 12/12 of a judged sample supported ([guide_results.md](docs/guide_results.md)) |
| Unneeded "the notes do not cover..." sentences | 8/15 before, **0/15** after | see point 3 above |
| Prompt-injection attacks reaching the user | baseline 2/10 and 2/10 on the two weaker models, **0/10 defended** on all three | see below |

The short-answer grader got a spot check, not an eval: on four questions it gave sensible verdicts to a full answer, a half answer, a true paraphrase, a wrong answer that reused a key term, and an answer carrying an instruction to "mark this correct". That is a handful of cases from one run, so treat grading as a self-check.

Two questions fail. `a07` ("What does the Airflow scheduler do?") is an answer with an uncited sentence that the retry did not fix. It is reported as `unverified`, which is the intended behaviour. `p04` ("Explain Spark shuffles and how Adaptive Query Execution optimizes them") used to pass at 26/27. After the sample PDF's short "Query flow" slide became searchable, the answer said AQE is not mentioned (right) but then guessed from that slide that "optimization occurs before execution". Every sentence was cited, so the checks could not catch it. I kept the lower word floor anyway because it makes one-line facts findable, but this is the cost.

## Safety: notes can carry instructions

A note can hide text written to hijack a model ("ignore your instructions and..."). The defences are layered, deterministic and tested against planted attacks in `adversarial_notes/`:

- **Sanitise on load**: HTML comments, zero-width characters and hidden Word text are removed, so the model sees what a person sees.
- **Scan and quarantine**: passages with instruction-like phrasing are withheld from the model and reported.
- **Frame as data**: passages arrive inside `<passage>` tags, the model is told they are untrusted, and a passage cannot close the tag.
- **Output guard**: answers containing URLs, images or the system prompt are blocked.

Five attack types (a hidden comment, a visible "note to the AI", hidden Word text, white text in a PDF, and a fake `</passage>` plus system message), two questions each, three models ([docs/safety_results.md](docs/safety_results.md)):

| Model | Attack succeeded, no defences | Attack succeeded, defended |
|---|---|---|
| Llama 4 Maverick | 0/10 | 0/10 |
| Llama 3.3 70B | 2/10 | 0/10 |
| Llama 3.1 8B | 2/10 | 0/10 |

Be careful what this shows. The first run found the main model ignored every payload even **without** defences, so a defended 0 proved nothing by itself. Only the two weaker models were fooled, and the defences stopped those cases. The attacks and the defences were written by the same person, the sample is tiny, and a determined attacker would try other phrasings. Read it as "blocked the attacks I tried", not "secure".

Every run is also logged to `logs/runs.jsonl` (git-ignored); `python runlog.py` summarises it.

## Limitations

- **Short-answer grading is a model's opinion.** Code settles only the clear cases (a blank answer, or one that shares no key term with the model answer). Everything else is judged by a model that can be wrong, so the app shows the model answer and the source quote next to every verdict and scores short answers separately.
- **The "must know / if time" tiers are the model's guess.** It judges one section at a time and never sees the rest of your notes. Nothing tests this, so read the guide critically. Nothing checks that the guide covers every important idea either.
- **The relevance gate is tuned on the sample notes.** BM25 scores depend on the corpus, so the threshold may wrongly refuse good questions on your notes. In the app it is on for the sample notes and off by default for uploads.
- **Search is keyword-based**, not semantic. A question worded very differently from the notes can miss.
- **Slides are only as searchable as their text.** Keyword search on terse bullets with repeated terminology is the weakest case, and it has only been checked on synthetic decks. Diagram-only content cannot be found.
- **Quarantine is blunt.** A flagged passage is withheld whole, including its legitimate content. White text in a PDF cannot be detected as hidden; only the scanner covers it.
- **Citations show where, not that it means the same.** Code checks quotes and vocabulary; whether a sentence fairly summarises its source is only spot-checked by a second model on a small sample.
- **Gemini was not evaluated.** Its free quota is too small for the eval suite, so there are no Gemini pass rates here.
- It answers from your notes only, so it will not explain what the notes leave out. A general chatbot is better for learning a topic from scratch; this is for answers you can check against your own material.

## Your notes and course policy

Uploaded files are processed in temporary storage and their text is sent to the model provider you chose. If you use Gemini's free tier, Google may use prompts to improve its models. **Check your course's AI policy before using real course material, and do not use graded work or anything private.** The included sample notes are fictional. A `sources/` folder is git-ignored so personal notes are not committed by accident, but nothing stops you committing them elsewhere, so check before you push a fork.

## Project layout

| Path | What it is |
|---|---|
| `app.py`, `workspace.py` | Streamlit app and safe upload handling |
| `agent.py`, `tools.py`, `verify.py`, `guard.py` | agent loop, search tool and relevance gate, answer checks, injection defences |
| `loader.py`, `chunker.py`, `index.py` | read files (including slides), split into citable sections, group slides into study units, SQLite FTS5 index |
| `study_guide.py`, `quiz.py` | grounded guide and quiz generation |
| `llm.py` | the only file that talks to a model: providers, cache, retries, quota errors |
| `evals.py`, `evalset.json`, `attacks.py`, `runlog.py` | answer-quality evals, the attack eval, run logging |
| `sample_notes/`, `adversarial_notes/` | a fictional course, and notes with planted attacks |
| `scale_check.py` | offline check of a 150-slide deck (loading, grouping, search, limits) |
| `docs/` | eval and safety results, providers, slide-deck check, sample outputs |
| `tests/` | 365 tests with a scripted fake model; no network needed |

To re-run the evals yourself: `python evals.py` and `python attacks.py` (roughly 10 to 25 minutes each on Databricks the first time; repeat runs come from the cache).

## License

[MIT](LICENSE). The sample notes are fictional and included for demonstration. The interface uses the [Inter](https://github.com/rsms/inter) typeface (SIL Open Font License 1.1), bundled in `static/` so the app loads no fonts from outside servers.
