"""verify.check_answer: deterministic, no model."""
import pytest

from verify import REFUSAL, check_answer

RETRIEVED = {
    "w1#shuffles-0": {
        "id": "w1#shuffles-0",
        "citation": "week1.md > Shuffles",
        "text": "A shuffle redistributes rows across the network. "
                "Shuffles are the most expensive operations in a Spark job.",
    },
    "w2#idem-0": {
        "id": "w2#idem-0",
        "citation": "week2.md > Idempotency",
        "text": "A task is **idempotent** if running it twice gives the same result "
                "as running it once.",
    },
}
S = "[week1.md > Shuffles]"
I = "[week2.md > Idempotency]"


def check(answer, retrieved=RETRIEVED):
    return check_answer(answer, retrieved)


# --- answers that should pass -------------------------------------------

def test_cited_answer_passes():
    assert check(f"Shuffles move rows across the network {S}.") == []


def test_exact_refusal_passes_even_with_nothing_retrieved():
    assert check(REFUSAL, {}) == []


def test_citation_after_the_full_stop_stays_with_its_sentence():
    assert check(f"Shuffles move rows across the network. {S}") == []


def test_every_citation_style_in_a_multi_source_answer_passes():
    assert check(f"Shuffles are costly {S}. A task is idempotent if reruns match {I}.") == []


@pytest.mark.parametrize("sentence", [
    "The notes do not cover how to tune shuffles.",
    "The notes don't mention Kafka.",
    "I can't find how Delta Lake MERGE works in your notes.",
    "I cannot find this topic in the notes.",
    "The notes do not explain the difference beyond listing examples.",
    "The notes don't say how the scheduler decides.",
])
def test_statements_about_missing_coverage_need_no_citation(sentence):
    assert check(f"Shuffles move rows across the network {S}. {sentence}") == []


# --- answers that should fail -------------------------------------------

def test_empty_answer_fails():
    assert check("   ") == ["The answer is empty."]


def test_uncited_sentence_is_flagged_and_named():
    problems = check(f"Shuffles are costly {S}. Spark is also very fast.")
    assert len(problems) == 1
    assert "No citation on" in problems[0] and "Spark is also very fast" in problems[0]


def test_every_sentence_needs_its_own_citation():
    # one citation at the end does not cover the sentences before it
    problems = check(f"Shuffles are costly. Rows cross the network. They are slow {S}.")
    assert len(problems) == 2


def test_bullets_are_checked_individually():
    problems = check(f"- Shuffles are costly {S}.\n- Spark is also very fast.")
    assert len(problems) == 1 and "Spark is also very fast" in problems[0]


def test_invented_citation_fails():
    problems = check("Shuffles are costly [week9.md > Nonexistent].")
    assert any("does not match any passage" in p for p in problems)


def test_real_looking_citation_for_a_passage_never_retrieved_fails():
    only_shuffles = {k: v for k, v in RETRIEVED.items() if k.startswith("w1")}
    problems = check(f"A task is idempotent {I}.", only_shuffles)
    assert any("week2.md > Idempotency" in p for p in problems)


def test_answering_without_retrieving_anything_fails():
    assert check(f"Shuffles are costly {S}.", {}) != []


def test_a_sentence_merely_containing_i_cant_find_is_not_exempt():
    # no mention of "notes", so it is not a statement about coverage
    problems = check(f"Shuffles are costly {S}. I can't find a faster approach.")
    assert len(problems) == 1


def test_leaked_tool_call_text_fails():
    problems = check("search_notes(query=Delta Lake MERGE)")
    assert any("tool-call text" in p for p in problems)


# --- quotes -------------------------------------------------------------

def test_quote_present_in_cited_passage_passes():
    assert check(f'The notes say "redistributes rows across the network" {S}.') == []


def test_quote_matching_ignores_case_markdown_and_whitespace():
    assert check(f'It says "A task is IDEMPOTENT  if running it" {I}.') == []


def test_fabricated_quote_fails():
    problems = check(f'The notes say "shuffles are completely free of cost" {S}.')
    assert any("Quoted text not found" in p for p in problems)


def test_short_quote_is_not_checked():
    assert check(f'The notes call it a "shuffle" {S}.') == []


def test_quote_from_an_uncited_passage_does_not_count():
    # the quote exists in the idempotency passage, but only the shuffle one is cited
    problems = check(f'It says "running it twice gives the same result" {S}.')
    assert any("Quoted text not found" in p for p in problems)


def test_a_positive_claim_about_the_notes_is_still_a_claim_and_needs_a_citation():
    problems = check(f"Shuffles are costly {S}. The notes explain that shuffles are free.")
    assert len(problems) == 1 and "The notes explain that shuffles are free" in problems[0]


# --- drop_unjustified_coverage ---------------------------------------------------------

from verify import drop_unjustified_coverage  # noqa: E402

PASSAGES = {"a": {"citation": "n.md > Idempotency",
                  "text": "A task is idempotent if running it twice gives the same result. "
                          "Retries and backfills re-run tasks, so tasks should be idempotent."}}
C = "[n.md > Idempotency]"


def test_a_generic_coverage_note_is_dropped():
    answer = f"Idempotent tasks give the same result when run twice {C}. The notes do not cover other potential reasons."
    kept, dropped = drop_unjustified_coverage(answer, "Why are idempotent tasks useful?", PASSAGES)
    assert kept == f"Idempotent tasks give the same result when run twice {C}."
    assert dropped == ["The notes do not cover other potential reasons."]


def test_a_note_contradicting_the_answer_is_dropped():
    answer = f"Retries re-run tasks {C}. The notes do not cover why idempotency matters for retries."
    kept, dropped = drop_unjustified_coverage(answer, "Why does idempotency matter for retries?", PASSAGES)
    assert dropped and "do not cover" not in kept


def test_a_note_naming_a_term_missing_from_the_passages_is_kept():
    answer = f"A task is idempotent if running it twice gives the same result {C}. The notes do not cover how Kafka transactions provide it."
    kept, dropped = drop_unjustified_coverage(answer, "What is idempotency, and how do Kafka transactions provide it?", PASSAGES)
    assert kept == answer and dropped == []


def test_a_short_missing_term_counts():
    answer = f"Tasks should be idempotent {C}. The notes do not cover how dbt does this."
    assert drop_unjustified_coverage(answer, "Are idempotent tasks used in dbt?", PASSAGES)[1] == []


def test_the_bare_refusal_sentence_is_never_dropped():
    answer = f"Tasks should be idempotent {C}. {REFUSAL}"
    assert drop_unjustified_coverage(answer, "What is idempotency, and how do Kafka transactions work?", PASSAGES) == (answer, [])


def test_a_pure_refusal_and_an_answer_of_only_notes_are_left_alone():
    assert drop_unjustified_coverage(REFUSAL, "q", PASSAGES) == (REFUSAL, [])
    only = "The notes do not cover other potential reasons."
    assert drop_unjustified_coverage(only, "Why are idempotent tasks useful?", PASSAGES) == (only, [])


def test_bullets_stay_tidy_when_a_note_is_dropped():
    answer = f"- Tasks should be idempotent {C}.\n- The notes do not cover other potential reasons.\n"
    kept, dropped = drop_unjustified_coverage(answer, "Why are idempotent tasks useful?", PASSAGES)
    assert kept == f"- Tasks should be idempotent {C}." and len(dropped) == 1
