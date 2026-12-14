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
