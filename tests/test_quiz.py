"""Quiz generation and validation. A scripted fake model stands in for the API."""
import json

import pytest

import quiz
from chunker import Chunk

CHUNK = Chunk(
    "a.md#idempotency-0", "a.md", "Idempotency",
    "A task is **idempotent** if running it twice with the same inputs gives the same "
    "result as running it once. This matters because retries and backfills re-run tasks.",
)


def good(**overrides):
    item = {
        "question": "What does it mean for a task to be idempotent?",
        "options": {"A": "Running it twice gives the same result as running it once",
                    "B": "It runs faster on the second attempt",
                    "C": "It never fails",
                    "D": "It only runs on weekdays"},
        "answer": "A",
        "evidence": "running it twice with the same inputs gives the same result as running it once",
    }
    item.update(overrides)
    return item


# --- parse_quiz_json ---------------------------------------------------------

@pytest.mark.parametrize("text", [
    '{"questions": []}',
    '```json\n{"questions": []}\n```',
    'Sure! Here you go:\n{"questions": []}\nHope that helps.',
])
def test_parse_tolerates_fences_and_chatter(text):
    assert quiz.parse_quiz_json(text) == {"questions": []}


@pytest.mark.parametrize("text", [None, "", "no json here", "{broken", "[1, 2]", '"just a string"'])
def test_parse_rejects_unusable_replies(text):
    assert quiz.parse_quiz_json(text) is None


# --- validate_item -------------------------------------------------------------

def test_a_good_item_passes():
    assert quiz.validate_item(good(), CHUNK) == []


def test_evidence_match_ignores_case_markdown_and_spacing():
    ev = "TASK is idempotent   if running it twice"
    assert quiz.validate_item(good(evidence=ev), CHUNK) == []


@pytest.mark.parametrize("change, expected", [
    ({"evidence": "retries are never needed because tasks never fail at all"}, "verbatim"),
    ({"evidence": "A task"}, "evidence missing"),
    ({"evidence": None}, "evidence missing"),
    ({"question": "  "}, "missing question"),
    ({"answer": "E"}, "answer is not one of"),
    ({"answer": None}, "answer is not one of"),
    ({"options": {"A": "x", "B": "y", "C": "z"}}, "options must be exactly"),
    ({"options": {"A": "x", "B": "y", "C": "z", "D": ""}}, "options must be exactly"),
    ({"options": {"A": "same", "B": "Same ", "C": "z", "D": "w"}}, "not all distinct"),
    ({"question": "According to the passage, what is idempotent?"}, "the passage"),
])
def test_each_defect_is_caught(change, expected):
    problems = quiz.validate_item(good(**change), CHUNK)
    assert any(expected in p for p in problems), problems


def test_option_text_that_refers_to_the_source_is_caught():
    options = dict(good()["options"], C="Whatever the text says")
    assert any("the passage/text/notes" in p for p in quiz.validate_item(good(options=options), CHUNK))


@pytest.mark.parametrize("junk", [None, "text", 5, []])
def test_non_object_items_are_rejected_without_crashing(junk):
    assert quiz.validate_item(junk, CHUNK) == ["item is not an object"]


# --- place_options ---------------------------------------------------------

def test_correct_answer_lands_round_robin_and_stays_correct():
    item = good()
    correct_text = item["options"]["A"]
    for position in range(8):
        options, letter = quiz.place_options(item, position, seed="s")
        assert letter == "ABCD"[position % 4]
        assert options[letter] == correct_text
        assert sorted(options.values()) == sorted(item["options"].values())  # nothing lost


def test_placement_is_deterministic():
    assert quiz.place_options(good(), 1, "s") == quiz.place_options(good(), 1, "s")


# --- generate_quiz with a scripted model -------------------------------------

class FakeModel:
    def __init__(self, script):
        self.script, self.seen = list(script), []

    def chat(self, messages, tools=None, model=None, max_tokens=0, temperature=0.0):
        self.seen.append(messages)
        text = self.script.pop(0)
        return {"content": text, "tool_calls": [], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}


@pytest.fixture
def model(monkeypatch):
    def install(script):
        fake = FakeModel(script)
        monkeypatch.setattr(quiz.llm, "chat", fake.chat)
        return fake
    return install


def reply(*items):
    return json.dumps({"questions": list(items)})


def test_valid_questions_become_quiz_items_with_code_attached_citation(model):
    model([reply(good())])
    res = quiz.generate_quiz([CHUNK], per_chunk=1)
    assert len(res.items) == 1 and res.rejected == []
    item = res.items[0]
    assert item["citation"] == "a.md > Idempotency" and item["chunk_id"] == CHUNK.id
    assert item["options"][item["answer"]] == "Running it twice gives the same result as running it once"


def test_invalid_questions_are_rejected_with_reasons_and_counted(model):
    bad = good(evidence="a completely invented sentence that is not in the notes at all")
    model([reply(good(), bad)])
    res = quiz.generate_quiz([CHUNK], per_chunk=2)
    assert len(res.items) == 1 and len(res.rejected) == 1 and res.attempted == 2
    assert "verbatim" in res.rejected[0]["problems"][0]


def test_extra_questions_beyond_per_chunk_are_ignored(model):
    model([reply(good(), good(), good())])
    assert len(quiz.generate_quiz([CHUNK], per_chunk=2).items) == 2


def test_unparseable_reply_is_retried_once_with_feedback(model):
    fake = model(["sorry, I cannot do that", reply(good())])
    res = quiz.generate_quiz([CHUNK], per_chunk=1)
    assert len(res.items) == 1 and len(fake.seen) == 2
    assert "not valid JSON" in fake.seen[1][-1]["content"]


def test_two_unparseable_replies_count_as_a_rejection(model):
    model(["nope", "still nope"])
    res = quiz.generate_quiz([CHUNK], per_chunk=1)
    assert res.items == [] and res.rejected[0]["problems"] == ["reply was not valid JSON"]


def test_tiny_chunks_are_skipped_without_calling_the_model(model):
    fake = model([])
    tiny = Chunk("a.md#t-0", "a.md", "Tiny", "Too short.")
    res = quiz.generate_quiz([tiny])
    assert res.items == [] and res.rejected == [] and fake.seen == []


def test_answers_are_spread_across_letters(model):
    chunks = [Chunk(f"a.md#c{i}-0", "a.md", f"C{i}", CHUNK.text) for i in range(8)]
    model([reply(good()) for _ in chunks])
    letters = [q["answer"] for q in quiz.generate_quiz(chunks, per_chunk=1).items]
    assert sorted(set(letters)) == list("ABCD") and letters.count("A") == 2


def test_markdown_lists_questions_then_answers_with_sources(model):
    model([reply(good())])
    md = quiz.render_markdown(quiz.generate_quiz([CHUNK], per_chunk=1).items, "T")
    assert md.startswith("# T") and "**1. What does it mean" in md
    assert "## Answers" in md and "Source: [a.md > Idempotency]" in md and "Evidence:" in md
