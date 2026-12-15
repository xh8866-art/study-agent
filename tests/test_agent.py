"""Agent loop tests with a scripted fake model. No network, no API."""
import json

import pytest

import agent
from chunker import Chunk
from index import build_index
from verify import REFUSAL

CITE = "[a.md > Shuffles]"


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "index.db"
    build_index([
        Chunk("a.md#shuffles-0", "a.md", "Shuffles",
              "A shuffle redistributes rows across the network and is expensive."),
        Chunk("b.md#idempotency-0", "b.md", "Idempotency",
              "An idempotent task gives the same result when run twice."),
    ], path)
    return path


def say(text, prompt=100, completion=20):
    return {"content": text, "tool_calls": [],
            "usage": {"prompt_tokens": prompt, "completion_tokens": completion}}


def call(query=None, arguments=None, name="search_notes", prompt=100, completion=20):
    args = arguments if arguments is not None else json.dumps({"query": query})
    return {"content": None,
            "tool_calls": [{"id": "call_1", "name": name, "arguments": args}],
            "usage": {"prompt_tokens": prompt, "completion_tokens": completion}}


class FakeModel:
    """Plays back scripted replies and remembers the messages of every call."""

    def __init__(self, script, repeat_last=False):
        self.script, self.repeat_last, self.seen = list(script), repeat_last, []

    def chat(self, messages, tools=None, model=None, max_tokens=0, temperature=0.0):
        self.seen.append(json.loads(json.dumps(messages)))  # snapshot, loop mutates it
        return self.script[0] if self.repeat_last else self.script.pop(0)


def run(*args, **kwargs):
    """These tests are about loop mechanics, on a two-passage index whose BM25 scores
    are far below the real notes' (so the relevance gate is switched off; see
    test_safety.py for the gate itself)."""
    kwargs.setdefault("min_score", None)
    return agent.run(*args, **kwargs)


@pytest.fixture
def model(monkeypatch):
    def install(script, **kw):
        fake = FakeModel(script, **kw)
        monkeypatch.setattr(agent.llm, "chat", fake.chat)
        return fake
    return install


# --- the happy path ------------------------------------------------------

def test_search_then_cited_answer(model, db):
    fake = model([call("shuffle"), say(f"Shuffles are expensive {CITE}.")])
    res = run("Why are shuffles slow?", db_path=db)
    assert res.status == "answered" and res.problems == []
    assert res.answer == f"Shuffles are expensive {CITE}."
    assert res.tokens == 240  # (100+20) per call, two calls
    assert res.steps[0]["result_ids"] == ["a.md#shuffles-0"]
    assert "a.md#shuffles-0" in res.retrieved
    # the second call saw the tool request and the passage, with its citation label
    msgs = fake.seen[1]
    assert msgs[-2]["tool_calls"][0]["function"]["name"] == "search_notes"
    assert msgs[-1]["role"] == "tool" and "[a.md > Shuffles]" in msgs[-1]["content"]


def test_refusal_after_an_empty_search_is_accepted(model, db):
    model([call("kafka"), say(REFUSAL)])
    res = run("How does Kafka work?", db_path=db)
    assert res.status == "answered" and res.answer == REFUSAL
    assert res.steps[0]["result_ids"] == []


# --- verification and the corrective retry --------------------------------

def test_rejected_answer_gets_one_revision(model, db):
    fake = model([call("shuffle"), say("Uncited claim."), say(f"Cited claim {CITE}.")])
    res = run("q", db_path=db)
    assert res.status == "answered" and res.answer == f"Cited claim {CITE}."
    revision = [s for s in res.steps if s["tool"] is None]
    assert len(revision) == 1 and "No citation on" in revision[0]["problems"][0]
    # the model was told exactly what failed
    assert "No citation on" in fake.seen[2][-1]["content"]
    assert fake.seen[2][-2] == {"role": "assistant", "content": "Uncited claim."}


def test_two_bad_answers_end_unverified_with_the_problems(model, db):
    model([call("shuffle"), say("bad one."), say("bad two.")])
    res = run("q", db_path=db)
    assert res.status == "unverified"
    assert res.answer == "bad two."  # kept so a UI can show it with a warning
    assert res.problems and "No citation on" in res.problems[0]


def test_citing_a_passage_that_was_never_retrieved_is_rejected(model, db):
    model([say(f"Shuffles are expensive {CITE}."), say(REFUSAL)])  # answers without searching
    res = run("q", db_path=db)
    first_problems = res.steps[0]["problems"]
    assert any("does not match any passage" in p for p in first_problems)
    assert res.status == "answered" and res.answer == REFUSAL


# --- caps ---------------------------------------------------------------

def test_step_cap_stops_a_model_that_keeps_searching(model, db):
    fake = model([call("shuffle")], repeat_last=True)
    res = run("q", max_steps=3, db_path=db)
    assert res.status == "step_limit" and res.answer is None
    assert len(fake.seen) == 3


def test_a_revision_uses_up_a_step(model, db):
    fake = model([call("shuffle"), say("bad."), say(f"good {CITE}.")])
    res = run("q", max_steps=2, db_path=db)  # search + rejected answer = 2 steps
    assert res.status == "step_limit" and res.answer is None
    assert len(fake.seen) == 2


def test_token_cap_stops_before_a_call_that_could_exceed_it(model, db):
    fake = model([call("shuffle", prompt=400, completion=100), say(f"x {CITE}.")])
    res = run("q", token_budget=1000, db_path=db)
    # 500 used; next call needs >= 400 (history) + 700 (reply reserve) > 1000
    assert res.status == "token_limit" and res.answer is None
    assert res.tokens == 500 and len(fake.seen) == 1


def test_token_cap_accounts_for_the_history_the_next_call_must_resend(model, db):
    # 500 used. A reply reserve alone (500 + 700 = 1200) fits in 1300, but the next
    # call also re-sends the 400-token prompt (500 + 400 + 700 = 1600), which does not.
    fake = model([call("shuffle", prompt=400, completion=100), say(f"x {CITE}.")])
    res = run("q", token_budget=1300, db_path=db)
    assert res.status == "token_limit" and len(fake.seen) == 1


def test_budget_smaller_than_one_reply_makes_no_call_at_all(model, db):
    fake = model([say("never used")])
    res = run("q", token_budget=500, db_path=db)
    assert res.status == "token_limit" and res.tokens == 0 and fake.seen == []


# --- bad tool calls are reported to the model, not raised ---------------

@pytest.mark.parametrize("bad_call, error_start", [
    (call(arguments="{oops"), "bad arguments"),
    (call(arguments='{"q": "shuffle"}'), "bad arguments"),         # missing "query"
    (call(arguments='{"query": 5}'), "bad arguments"),             # wrong type
    (call(arguments="[]"), "bad arguments"),                       # not an object
    (call(query="x", name="delete_everything"), "unknown tool"),
])
def test_bad_tool_call_is_returned_to_the_model_as_an_error(model, db, bad_call, error_start):
    fake = model([bad_call, say(REFUSAL)])
    res = run("q", db_path=db)
    assert res.steps[0]["error"].startswith(error_start)
    assert fake.seen[1][-1]["role"] == "tool"
    assert fake.seen[1][-1]["content"].startswith("ERROR:")
    assert res.status == "answered"  # the run continued and recovered


# --- unjustified coverage notes -------------------------------------------------------

NOTE = "The notes do not cover other potential reasons."


def test_a_generic_coverage_note_is_removed_and_logged(model, db, tmp_path):
    model([call("shuffle"), say(f"Shuffles are expensive {CITE}. {NOTE}")])
    log = tmp_path / "r.jsonl"
    res = run("Why are shuffles slow?", db_path=db, log_path=log)
    assert res.status == "answered" and res.answer == f"Shuffles are expensive {CITE}."
    assert res.dropped_notes == [NOTE]
    import runlog
    assert runlog.read_log(log)[0]["dropped_coverage_notes"] == [NOTE]


def test_the_unguarded_baseline_keeps_its_coverage_note(model, db):
    model([call("shuffle"), say(f"Shuffles are expensive {CITE}. {NOTE}")])
    res = run("Why are shuffles slow?", db_path=db, guard=False)
    assert NOTE in res.answer and res.dropped_notes == []


def test_a_note_about_a_missing_part_of_the_question_survives(model, db):
    answer = f"Shuffles are expensive {CITE}. The notes do not cover how Kafka handles them."
    model([call("shuffle"), say(answer)])
    res = run("Why are shuffles slow and how does Kafka handle them?", db_path=db)
    assert res.answer == answer and res.dropped_notes == []


def test_a_tool_calls_extra_data_is_sent_back_to_the_model(model, db):
    sig = {"google": {"thought_signature": "sig"}}
    first = call("shuffle")
    first["tool_calls"][0]["extra_content"] = sig
    fake = model([first, say(f"Shuffles are expensive {CITE}.")])
    run("Why are shuffles slow?", db_path=db)
    echoed = fake.seen[1][2]["tool_calls"][0]
    assert echoed["extra_content"] == sig and echoed["function"]["name"] == "search_notes"
