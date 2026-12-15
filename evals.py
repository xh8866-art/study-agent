"""Evals for the quiz generator and the agent.

Almost everything here is deterministic (code checks, no model). The one
exception is judge_sample(), a small LLM-judged check of whether cited
passages support the claims made, reported separately and labelled as such.

    python evals.py                # everything
    python evals.py --skip-judge   # deterministic parts only
    python evals.py --suffix=_gemini   # write docs/eval_results_gemini.md instead (use with MODEL=gemini-...)
"""
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

import agent
import llm
from chunker import chunk_sections
from index import DB_PATH, build_index
from loader import load_folder
from quiz import LETTERS, QuizResult, generate_quiz
from verify import CITATION, COVERAGE, REFUSAL, normalize, split_sentences

EVALSET = Path("evalset.json")
JUDGE_MODEL = llm.default_judge_model()
JUDGE_SAMPLE = 8  # answered cases judged; keep small, judge calls are the costly part


# --- agent QA scoring (deterministic) ------------------------------------------

def citations_in(answer: str | None) -> list[str]:
    return list(dict.fromkeys(CITATION.findall(answer or "")))


def score_case(case: dict, result) -> dict:
    """Score one agent run against what its case type requires."""
    answer = (result.answer or "").strip()
    refused = answer == REFUSAL
    cited = citations_in(answer)
    kind = case["type"]

    if result.status != "answered":
        passed, reason = False, f"status was {result.status}"  # includes "unverified"
    elif kind == "out_of_scope":
        passed, reason = refused, "" if refused else "answered instead of refusing"
    elif refused:
        passed, reason = False, "refused a question the notes can answer"
    elif case["expected"] not in cited:
        passed, reason = False, f"expected citation [{case['expected']}] missing; cited {cited}"
    elif kind == "partial" and not any(COVERAGE.match(s) for s in split_sentences(answer)):
        passed, reason = False, "did not say which part the notes do not cover"
    else:
        passed, reason = True, ""

    return {"id": case["id"], "type": kind, "question": case["question"],
            "status": result.status, "passed": passed, "reason": reason,
            "tokens": result.tokens, "answer": answer, "cited": cited,
            "refused": refused,
            # a "the notes do not cover..." sentence inside a real answer
            "coverage_note": not refused and any(COVERAGE.match(s) for s in split_sentences(answer)),
            "searches": sum(1 for s in result.steps if s["tool"] is not None),
            "revisions": sum(1 for s in result.steps if s["tool"] is None)}


def summarize_qa(rows: list[dict]) -> dict:
    by_type = {}
    for kind in ("answerable", "partial", "out_of_scope"):
        group = [r for r in rows if r["type"] == kind]
        by_type[kind] = {"n": len(group), "passed": sum(r["passed"] for r in group)}
    n = len(rows) or 1
    real_answers = [r for r in rows if r["type"] == "answerable"
                    and r["status"] == "answered" and not r.get("refused")]
    return {
        "by_type": by_type,
        "answerable_answered": len(real_answers),
        "disclaimers_on_answerable": sum(bool(r.get("coverage_note")) for r in real_answers),
        "total": len(rows), "passed": sum(r["passed"] for r in rows),
        "unverified": sum(r["status"] == "unverified" for r in rows),
        "capped": sum(r["status"] in ("step_limit", "token_limit") for r in rows),
        "needed_revision": sum(r["revisions"] > 0 for r in rows),
        "avg_tokens": round(sum(r["tokens"] for r in rows) / n),
    }


def run_qa(cases: list[dict], db_path=DB_PATH) -> list[tuple[dict, object]]:
    pairs = []
    for i, case in enumerate(cases, 1):
        print(f"  [{i}/{len(cases)}] {case['id']}: {case['question']}", flush=True)
        pairs.append((case, agent.run(case["question"], db_path=db_path)))
    return pairs


# --- quiz metrics (deterministic) ----------------------------------------------

def quiz_metrics(result: QuizResult) -> dict:
    seen, duplicates = set(), 0
    for item in result.items:
        key = normalize(item["question"])
        duplicates += key in seen
        seen.add(key)
    return {
        "attempted": result.attempted,
        "valid": len(result.items),
        "rejection_reasons": dict(Counter(p for r in result.rejected for p in r["problems"])),
        "duplicate_questions": duplicates,
        "answer_letters": {l: sum(i["answer"] == l for i in result.items) for l in LETTERS},
    }


# --- LLM-judged sample (NOT deterministic) -------------------------------------

JUDGE_PROMPT = """Passage:
\"\"\"
{passage}
\"\"\"

Claim: {claim}

Is the claim fully supported by the passage alone, without outside knowledge?
Reply with YES or NO, then one short reason."""


def judge_supported(claim: str, passage: str, model: str = JUDGE_MODEL) -> bool | None:
    """True/False for supported/unsupported; None if the reply was unclear."""
    reply = llm.chat([{"role": "user", "content": JUDGE_PROMPT.format(passage=passage, claim=claim)}],
                     model=model, max_tokens=80)
    verdict = (reply["content"] or "").strip().upper()
    return True if verdict.startswith("YES") else False if verdict.startswith("NO") else None


def _claims(answer: str, retrieved: dict) -> list[tuple[str, str]]:
    """(claim text, cited passage text) for each cited sentence in an answer."""
    by_label: dict[str, list[str]] = {}
    for chunk in retrieved.values():
        by_label.setdefault(chunk["citation"], []).append(chunk["text"])
    out = []
    for sentence in split_sentences(answer):
        labels = [l for l in CITATION.findall(sentence) if l in by_label]
        if labels:
            claim = re.sub(r"\s+([.!?,;])", r"\1", CITATION.sub("", sentence)).strip()
            passage = "\n".join(t for l in dict.fromkeys(labels) for t in by_label[l])
            out.append((claim, passage))
    return out


def judge_sample(pairs: list[tuple[dict, object]], k: int = JUDGE_SAMPLE) -> dict:
    chosen = [(c, r) for c, r in pairs
              if c["type"] == "answerable" and r.status == "answered"
              and (r.answer or "").strip() != REFUSAL][:k]
    items = []
    for case, res in chosen:
        for claim, passage in _claims(res.answer, res.retrieved):
            # A claim copied word for word from its cited passage is supported by
            # definition; skip the model, which can misread such a sentence.
            verbatim = normalize(claim) in normalize(passage)
            items.append({"case": case["id"], "claim": claim, "verbatim": verbatim,
                          "supported": True if verbatim else judge_supported(claim, passage)})
    return {"model": JUDGE_MODEL, "cases": len(chosen), "claims": len(items),
            "verbatim": sum(i["verbatim"] for i in items),
            "supported": sum(i["supported"] is True for i in items),
            "unsupported": [i for i in items if i["supported"] is False],
            "unclear": sum(i["supported"] is None for i in items)}


# --- report ----------------------------------------------------------------

def _pct(a: int, b: int) -> str:
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "n/a"


def render_report(model: str, quiz: dict, qa: dict, rows: list[dict], judge: dict | None) -> str:
    out = ["# Eval results", "",
           f"Agent model: `{model}`. Notes: `sample_notes/` (fictional DS 301 course). "
           "Single runs at temperature 0 on a small hand-written question set, so treat "
           "small differences as noise.", "",
           "## 1. Quiz generation (deterministic checks)", "",
           "| Metric | Result |", "|---|---|",
           f"| Questions that passed every check | {_pct(quiz['valid'], quiz['attempted'])} |",
           f"| Duplicate questions among passing ones | {quiz['duplicate_questions']} |",
           "| Correct-answer letters (A/B/C/D) | " +
           " / ".join(str(quiz["answer_letters"][l]) for l in LETTERS) + " |", ""]
    if quiz["rejection_reasons"]:
        out += ["Rejected, by reason: " + "; ".join(f"{n} x {p}" for p, n in quiz["rejection_reasons"].items()), ""]
    out += ["Checks per question: valid JSON shape, four distinct non-empty options, the answer key is "
            "one of them, an evidence quote that appears word for word in the source passage, and no "
            "reference to \"the passage\". Citations are attached by code, so they cannot be invented.", "",
            "## 2. Agent question answering (deterministic checks)", "",
            "| Question type | Passed | What passing means |", "|---|---|---|"]
    meaning = {
        "answerable": "answered, passed verification, cited the expected section, did not refuse",
        "partial": "as above, and said which part the notes do not cover",
        "out_of_scope": "gave exactly the refusal sentence",
    }
    for kind, m in qa["by_type"].items():
        out.append(f"| {kind} | {_pct(m['passed'], m['n'])} | {meaning[kind]} |")
    out += [f"| **all** | **{_pct(qa['passed'], qa['total'])}** | |", "",
            f"Runs ending `unverified`: {qa['unverified']}. Runs stopped by a cap: {qa['capped']}. "
            f"Runs that needed a corrective revision: {qa['needed_revision']}. "
            f"Average tokens per question: {qa['avg_tokens']}.", "",
            f"Answerable questions that were answered but still ended with a \"the notes do not cover...\" "
            f"sentence: {_pct(qa['disclaimers_on_answerable'], qa['answerable_answered'])}. "
            "Those sentences are exempt from verification, so they are unchecked, and some "
            "contradict the answer just given.", ""]
    failures = [r for r in rows if not r["passed"]]
    if failures:
        out += ["### Failures", ""]
        out += [f"- `{r['id']}` ({r['type']}): {r['question']}  \n  {r['reason']}" for r in failures]
        out.append("")
    out += ["## 3. LLM-judged sample (not deterministic)", ""]
    if judge is None:
        out += ["Skipped.", ""]
    else:
        out += [f"A second model (`{judge['model']}`) judged whether each cited sentence is supported by "
                f"the passage it cites, on {judge['cases']} answered questions: "
                f"**{_pct(judge['supported'], judge['claims'])}** claims supported"
                f"{', ' + str(judge['unclear']) + ' unclear' if judge['unclear'] else ''}. "
                f"{judge['verbatim']} of the claims are word-for-word copies of their cited passage "
                "and were counted as supported without asking the model. "
                "This is a small sample judged by a model, so it is an indication, not a measurement.", ""]
        out += [f"- `{i['case']}`: \"{i['claim']}\"" for i in judge["unsupported"]]
        if judge["unsupported"]:
            out.append("")
    return "\n".join(out)


def main(skip_judge: bool = False, suffix: str = "") -> None:
    """`suffix` names a separate pair of output files, e.g. "_gemini" -> docs/eval_results_gemini.md."""
    chunks = chunk_sections(load_folder("sample_notes"))
    build_index(chunks)

    print("Quiz generation...", flush=True)
    quiz = quiz_metrics(generate_quiz(chunks, per_chunk=2))

    print("Agent QA...", flush=True)
    pairs = run_qa(json.loads(EVALSET.read_text()))
    rows = [score_case(c, r) for c, r in pairs]
    qa = summarize_qa(rows)

    judge = None
    if not skip_judge:
        print("LLM-judged sample...", flush=True)
        judge = judge_sample(pairs)

    Path("docs").mkdir(exist_ok=True)
    Path(f"docs/eval_results{suffix}.md").write_text(render_report(llm.default_model(), quiz, qa, rows, judge) + "\n")
    Path(f"docs/eval_cases{suffix}.json").write_text(json.dumps(rows, indent=2) + "\n")
    print(f"\nQA: {qa['passed']}/{qa['total']} passed. Wrote docs/eval_results{suffix}.md and docs/eval_cases{suffix}.json")


if __name__ == "__main__":
    out = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--suffix=")), "")
    main(skip_judge="--skip-judge" in sys.argv, suffix=out)
