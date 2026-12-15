"""The Streamlit app, driven with Streamlit's AppTest and a scripted fake model."""
import json
import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import llm
from tests.fakes import FakeModel, call, say

CITE = "[week2_airflow_orchestration.md > Idempotency]"


@pytest.fixture(autouse=True)
def creds(monkeypatch):
    monkeypatch.setenv("DATABRICKS_HOST", "https://x.invalid")
    monkeypatch.setenv("DATABRICKS_TOKEN", "t")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.delenv("MODEL", raising=False)
    monkeypatch.delenv("PROVIDER", raising=False)


def new_app():
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    return at


def install(monkeypatch, fn):
    monkeypatch.setattr(llm, "chat", fn)


def passage_of(messages):
    text = messages[-1]["content"]
    m = re.search(r"<passage>\n(.*?)\n</passage>", text, re.S) or re.search(r'"""\n(.*?)\n"""', text, re.S)
    return m.group(1)


def content_fake(messages, tools=None, model=None, max_tokens=0, temperature=0.0):
    """Answers guide and quiz prompts with valid JSON built from the passage itself."""
    passage = passage_of(messages)
    quote = " ".join(re.sub(r"[*_`#]", "", passage).split()[:10])
    if "study points" in messages[-1]["content"]:
        body = {"points": [{"point": quote, "importance": "core", "evidence": quote}]}
    else:
        body = {"questions": [{"question": f"Which phrase starts this passage: {quote[:25]}?",
                               "options": {"A": quote, "B": "Something unrelated to it",
                                           "C": "Another wrong choice", "D": "A fourth wrong choice"},
                               "answer": "A", "evidence": quote}]}
    return {"content": json.dumps(body), "tool_calls": [], "usage": {"prompt_tokens": 50, "completion_tokens": 20}}


def test_the_app_loads_with_sample_notes_and_three_tabs():
    at = new_app()
    assert at.title[0].value.endswith("Study agent")
    assert [t.label for t in at.tabs] == ["Ask", "Study guide", "Quiz"]
    assert "5 file(s)" in at.sidebar.caption[0].value


def test_a_question_gets_a_cited_answer(monkeypatch):
    fake = FakeModel([call("idempotency"), say(f"A task is idempotent if running it twice gives the same result. {CITE}")])
    install(monkeypatch, fake.chat)
    at = new_app()
    at.chat_input[0].set_value("What is idempotency?").run()
    assert not at.exception
    assert any(CITE in m.value for m in at.markdown)
    assert len(at.session_state["history"]) == 1
    assert at.session_state["history"][0]["result"].status == "answered"


def test_a_refusal_is_shown_as_info(monkeypatch):
    install(monkeypatch, FakeModel([call("idempotency"), say("I can't find this in your notes.")]).chat)
    at = new_app()
    at.chat_input[0].set_value("What is idempotency?").run()
    assert any("can't find this in your notes" in i.value for i in at.info)


def test_an_unverifiable_answer_is_flagged_not_trusted(monkeypatch):
    uncited = say("Idempotent tasks are great.")
    install(monkeypatch, FakeModel([call("idempotency"), uncited, uncited]).chat)
    at = new_app()
    at.chat_input[0].set_value("What is idempotency?").run()
    assert at.session_state["history"][0]["result"].status == "unverified"
    assert any("could not verify" in w.value for w in at.warning)


def test_a_failing_model_call_shows_an_error_instead_of_crashing(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("provider is down")
    install(monkeypatch, boom)
    at = new_app()
    at.chat_input[0].set_value("What is idempotency?").run()
    assert not at.exception
    assert any("provider is down" in e.value for e in at.error)


def test_missing_credentials_disable_asking_and_say_why(monkeypatch):
    monkeypatch.delenv("DATABRICKS_TOKEN")
    at = new_app()
    assert at.chat_input[0].disabled
    assert any("DATABRICKS_TOKEN" in e.value for e in at.sidebar.error)


def test_choosing_gemini_checks_for_the_gemini_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    at = new_app()
    at.sidebar.selectbox(key="model").set_value("gemini-2.5-flash").run()
    assert any("GEMINI_API_KEY" in e.value for e in at.sidebar.error) and at.chat_input[0].disabled


def test_own_notes_mode_waits_for_an_upload():
    at = new_app()
    at.sidebar.radio(key="source").set_value("My own notes").run()
    assert not at.exception
    assert any("Upload your notes" in i.value for i in at.info)
    assert any("AI policy" in w.value for w in at.sidebar.warning)
    assert len(at.tabs) == 0   # stopped before the tabs


def test_the_weak_match_gate_defaults_on_for_sample_notes_and_off_for_uploads():
    at = new_app()
    assert at.sidebar.checkbox(key="gate-Sample notes (fictional DS 301)").value is True
    from workspace import build_workspace
    at.session_state["upload_ws"] = build_workspace("sample_notes")   # as if uploaded
    at.sidebar.radio(key="source").set_value("My own notes").run()
    assert not at.exception
    assert at.sidebar.checkbox(key="gate-My own notes").value is False


def test_study_guide_tab_builds_a_cited_guide(monkeypatch):
    install(monkeypatch, content_fake)
    at = new_app()
    at.tabs[1].button(key="guide_go").click().run()
    assert not at.exception, at.exception
    text, metrics = at.session_state["guide"]
    assert "## Must know" in text and metrics["passed"] > 5
    assert all(l.endswith("]") for l in text.splitlines() if l.startswith("- "))


def test_study_guide_for_an_unmatched_topic_says_so(monkeypatch):
    install(monkeypatch, content_fake)
    at = new_app()
    at.tabs[1].text_input(key="guide_topic").set_value("kubernetes autoscaling")
    at.tabs[1].button(key="guide_go").click().run()
    assert "No section of your notes matches" in at.session_state["guide"][0]


def test_quiz_is_taken_and_scored(monkeypatch):
    install(monkeypatch, content_fake)
    at = new_app()
    at.tabs[2].slider(key="quiz_n").set_value(3)
    at.tabs[2].button(key="quiz_go").click().run()
    assert not at.exception, at.exception
    state = at.session_state["quiz"]
    assert len(state["items"]) == 3
    version = state["version"]
    for i, item in enumerate(state["items"]):
        # answer the first two correctly and the last one wrongly
        wrong = next(l for l in "ABCD" if l != item["answer"])
        at.radio(key=f"q{version}-{i}").set_value(item["answer"] if i < 2 else wrong)
    at.button(key="quiz_check").click().run()
    assert any("Score: 2 / 3" in s.value for s in at.success)
    assert any("Evidence:" in m.value for m in at.markdown)
