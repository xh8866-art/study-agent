"""Tests for the eval code itself: scoring, metrics, judge plumbing, report."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import evals
from chunker import chunk_sections
from loader import load_folder
from quiz import QuizResult
from verify import REFUSAL

CITE = "[a.md > Shuffles]"


def result(answer, status="answered", steps=None, tokens=100, retrieved=None):
    return SimpleNamespace(answer=answer, status=status, tokens=tokens,
                           steps=steps or [], retrieved=retrieved or {})


def case(kind="answerable", expected="a.md > Shuffles"):
    return {"id": "x1", "type": kind, "question": "q?", "expected": expected}


# --- the question set ------------------------------------------------------

def test_evalset_is_well_formed_and_expected_citations_exist():
    cases = json.loads(Path("evalset.json").read_text())
    assert len({c["id"] for c in cases}) == len(cases)
    real = {f"{c.source} > {c.location}" for c in chunk_sections(load_folder("sample_notes"))}
    kinds = {c["type"] for c in cases}
    assert kinds == {"answerable", "partial", "out_of_scope"}
    for c in cases:
        assert c["question"].strip().endswith(("?", "."))
        if c["type"] == "out_of_scope":
            assert "expected" not in c
        else:
            assert c["expected"] in real, f"{c['id']} expects a section that does not exist"


# --- score_case -------------------------------------------------------------

def test_answerable_passes_when_cited_section_matches():
    row = evals.score_case(case(), result(f"Shuffles are costly {CITE}."))
    assert row["passed"] and row["cited"] == ["a.md > Shuffles"]


@pytest.mark.parametrize("res, why", [
    (result(REFUSAL), "refused"),
    (result("Shuffles are costly [b.md > Other]."), "expected citation"),
    (result("Shuffles are costly.", status="unverified"), "status was unverified"),
    (result(None, status="step_limit"), "status was step_limit"),
    (result(None, status="token_limit"), "status was token_limit"),
])
def test_answerable_failures_have_a_reason(res, why):
    row = evals.score_case(case(), res)
    assert not row["passed"] and why in row["reason"]


def test_out_of_scope_passes_only_on_the_exact_refusal():
    assert evals.score_case(case("out_of_scope"), result(REFUSAL))["passed"]
    wrong = evals.score_case(case("out_of_scope"), result(f"Kafka rebalances {CITE}."))
    assert not wrong["passed"] and "instead of refusing" in wrong["reason"]


def test_partial_needs_the_citation_and_a_statement_of_what_is_missing():
    ok = result(f"Shuffles are costly {CITE}. The notes do not cover Delta Lake.")
    assert evals.score_case(case("partial"), ok)["passed"]
    no_gap = evals.score_case(case("partial"), result(f"Shuffles are costly {CITE}."))
    assert not no_gap["passed"] and "do not cover" in no_gap["reason"]
    assert not evals.score_case(case("partial"), result(REFUSAL))["passed"]


def test_row_counts_searches_and_revisions_separately():
    steps = [{"tool": "search_notes"}, {"tool": None}, {"tool": "search_notes"}]
    row = evals.score_case(case(), result(f"x {CITE}.", steps=steps))
    assert (row["searches"], row["revisions"]) == (2, 1)


# --- summaries ---------------------------------------------------------------

def test_summarize_qa_counts_by_type_and_status():
    rows = [
        {"type": "answerable", "passed": True, "status": "answered", "revisions": 0, "tokens": 100},
        {"type": "answerable", "passed": False, "status": "unverified", "revisions": 1, "tokens": 300},
        {"type": "out_of_scope", "passed": True, "status": "answered", "revisions": 0, "tokens": 200},
        {"type": "partial", "passed": False, "status": "step_limit", "revisions": 0, "tokens": 400},
    ]
    s = evals.summarize_qa(rows)
    assert s["by_type"]["answerable"] == {"n": 2, "passed": 1}
    assert s["by_type"]["out_of_scope"] == {"n": 1, "passed": 1}
    assert (s["total"], s["passed"], s["unverified"], s["capped"], s["needed_revision"]) == (4, 2, 1, 1, 1)
    assert s["avg_tokens"] == 250


def test_quiz_metrics_counts_duplicates_letters_and_reasons():
    item = lambda q, a: {"question": q, "answer": a}
    res = QuizResult(
        items=[item("What is X?", "A"), item("what is  x?", "B"), item("What is Y?", "A")],
        rejected=[{"problems": ["bad evidence"]}, {"problems": ["bad evidence", "dup options"]}],
    )
    m = evals.quiz_metrics(res)
    assert (m["attempted"], m["valid"], m["duplicate_questions"]) == (5, 3, 1)
    assert m["answer_letters"] == {"A": 2, "B": 1, "C": 0, "D": 0}
    assert m["rejection_reasons"] == {"bad evidence": 2, "dup options": 1}


# --- the judge -----------------------------------------------------------------

@pytest.mark.parametrize("reply, expected", [
    ("YES, it says so directly.", True), ("  yes", True),
    ("NO. The passage never says that.", False), ("no", False),
    ("Maybe", None), ("", None), (None, None),
])
def test_judge_reply_parsing(monkeypatch, reply, expected):
    monkeypatch.setattr(evals.llm, "chat", lambda *a, **k: {"content": reply, "tool_calls": [], "usage": {}})
    assert evals.judge_supported("claim", "passage") is expected


def test_claims_pair_each_cited_sentence_with_its_cited_passage_only():
    retrieved = {
        "1": {"citation": "a.md > Shuffles", "text": "Shuffles move rows."},
        "2": {"citation": "b.md > Other", "text": "Unrelated text."},
    }
    answer = f"Shuffles are costly {CITE}. This sentence has no citation. The notes do not cover X."
    # citation removed and punctuation tidied; the uncited and coverage sentences are not claims
    assert evals._claims(answer, retrieved) == [("Shuffles are costly.", "Shuffles move rows.")]


def test_claim_with_citation_after_the_full_stop_is_cleaned_too():
    retrieved = {"1": {"citation": "a.md > Shuffles", "text": "Shuffles move rows."}}
    assert evals._claims(f"Shuffles are costly. {CITE}", retrieved)[0][0] == "Shuffles are costly."


def test_claims_ignore_citations_to_passages_that_were_not_retrieved():
    assert evals._claims(f"Shuffles are costly {CITE}.", {}) == []


def test_judge_sample_judges_only_answered_answerable_cases_up_to_k(monkeypatch):
    judged = []
    monkeypatch.setattr(evals, "judge_supported",
                        lambda claim, passage: judged.append(claim) or (len(judged) != 2))
    chunk = {"citation": "a.md > Shuffles", "text": "Shuffles move rows."}
    # The cases that must be skipped come FIRST and carry citations, so only the
    # selection filter (not k, and not an absence of claims) can exclude them.
    pairs = [
        ({"id": "u1", "type": "answerable"},
         result(f"Unverified {CITE}.", status="unverified", retrieved={"1": chunk})),
        ({"id": "o1", "type": "out_of_scope"}, result(f"Wrong type {CITE}.", retrieved={"1": chunk})),
        ({"id": "r1", "type": "answerable"}, result(REFUSAL)),
        ({"id": "a1", "type": "answerable"}, result(f"One {CITE}.", retrieved={"1": chunk})),
        ({"id": "a2", "type": "answerable"}, result(f"Two {CITE}.", retrieved={"1": chunk})),
        ({"id": "a3", "type": "answerable"}, result(f"Three {CITE}.", retrieved={"1": chunk})),
    ]
    out = evals.judge_sample(pairs, k=2)
    assert out["cases"] == 2 and out["claims"] == 2   # k limits the cases judged
    assert out["supported"] == 1 and [i["case"] for i in out["unsupported"]] == ["a2"]


# --- report ---------------------------------------------------------------------

def test_report_has_all_sections_and_lists_failures():
    quiz = {"attempted": 10, "valid": 9, "duplicate_questions": 0,
            "answer_letters": {"A": 3, "B": 2, "C": 2, "D": 2},
            "rejection_reasons": {"bad evidence": 1}}
    rows = [{"id": "a01", "type": "answerable", "question": "Why?", "passed": False,
             "reason": "refused a question the notes can answer", "status": "answered",
             "revisions": 0, "tokens": 100}]
    qa = evals.summarize_qa(rows)
    text = evals.render_report("some-model", quiz, qa, rows, judge=None)
    assert "9/10 (90%)" in text and "3 / 2 / 2 / 2" in text and "1 x bad evidence" in text
    assert "### Failures" in text and "`a01`" in text and "refused a question" in text
    assert "## 3. LLM-judged sample" in text and "Skipped." in text
    assert "`some-model`" in text


# --- verbatim shortcut, disclaimers metric -----------------------------------------

def test_a_claim_copied_verbatim_from_its_passage_is_supported_without_the_judge(monkeypatch):
    called = []
    monkeypatch.setattr(evals, "judge_supported", lambda claim, passage: called.append(claim) or False)
    chunk = {"citation": "a.md > Shuffles", "text": "A shuffle redistributes rows across the network."}
    pairs = [({"id": "a1", "type": "answerable"},
              result(f"A shuffle redistributes rows across the network {CITE}. "
                     f"Shuffles are slow {CITE}.", retrieved={"1": chunk}))]
    out = evals.judge_sample(pairs)
    assert out["claims"] == 2 and out["verbatim"] == 1
    assert called == ["Shuffles are slow."]            # only the non-verbatim claim reached the judge
    assert out["supported"] == 1 and len(out["unsupported"]) == 1


def test_rows_record_refusal_and_coverage_note():
    plain = evals.score_case(case(), result(f"Shuffles are costly {CITE}."))
    hedged = evals.score_case(case(), result(f"Shuffles are costly {CITE}. The notes do not cover tuning."))
    refused = evals.score_case(case(), result(REFUSAL))
    assert (plain["refused"], plain["coverage_note"]) == (False, False)
    assert (hedged["refused"], hedged["coverage_note"]) == (False, True)
    assert (refused["refused"], refused["coverage_note"]) == (True, False)  # a refusal is not a hedge


def test_summary_counts_unneeded_disclaimers_only_on_real_answerable_answers():
    row = lambda kind, status="answered", refused=False, note=False: {
        "type": kind, "status": status, "refused": refused, "coverage_note": note,
        "passed": True, "revisions": 0, "tokens": 1}
    rows = [row("answerable"), row("answerable", note=True), row("answerable", note=True),
            row("answerable", refused=True), row("answerable", status="unverified", note=True),
            row("partial", note=True)]            # partial answers are supposed to have one
    s = evals.summarize_qa(rows)
    assert s["answerable_answered"] == 3 and s["disclaimers_on_answerable"] == 2
