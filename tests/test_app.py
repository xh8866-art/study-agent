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


GRADER_VERDICT = {"value": "correct"}


def passage_of(messages):
    text = messages[-1]["content"]
    m = re.search(r"<passage>\n(.*?)\n</passage>", text, re.S) or re.search(r'"""\n(.*?)\n"""', text, re.S)
    return m.group(1)


def content_fake(messages, tools=None, model=None, max_tokens=0, temperature=0.0):
    """Answers guide and quiz prompts with valid JSON built from the passage itself."""
    if messages[0]["content"].startswith("You grade"):
        return {"content": json.dumps({"verdict": GRADER_VERDICT["value"], "feedback": "Scripted feedback."}),
                "tool_calls": [], "usage": {"prompt_tokens": 50, "completion_tokens": 20}}
    passage = passage_of(messages)
    quote = " ".join(re.sub(r"[*_`#]", "", passage).split()[:10])
    prompt = messages[-1]["content"]
    if "study points" in prompt:
        body = {"points": [{"point": quote, "importance": "core", "evidence": quote}]}
    elif "select all that apply" in prompt:
        words = quote.split()
        a, c = " ".join(words[:5]), " ".join(words[5:10])
        body = {"questions": [{"question": f"Which of these appear near the start: {quote[:20]}?",
                               "options": {"A": a, "B": "An unrelated claim", "C": c, "D": "Another wrong choice"},
                               "answers": ["A", "C"], "evidence": {"A": a, "C": c}}]}
    elif "short-answer" in prompt:
        body = {"questions": [{"question": f"Complete the thought: {quote[:25]}?", "answer": quote, "evidence": quote}]}
    else:
        body = {"questions": [{"question": f"Which phrase starts this passage: {quote[:25]}?",
                               "options": {"A": quote, "B": "Something unrelated to it",
                                           "C": "Another wrong choice", "D": "A fourth wrong choice"},
                               "answer": "A", "evidence": quote}]}
    return {"content": json.dumps(body), "tool_calls": [], "usage": {"prompt_tokens": 50, "completion_tokens": 20}}


def test_the_app_loads_with_sample_notes_and_three_tabs():
    at = new_app()
    assert any("Study agent" in m.value and "app-title" in m.value for m in at.markdown)
    assert at.segmented_control(key="view").options == ["Ask", "Study guide", "Quiz"]
    assert at.segmented_control(key="view").value == "Ask"
    assert re.fullmatch(r"5 file\(s\), \d+ sections", at.sidebar.caption[0].value)
    listed = [c.value for c in at.sidebar.caption[1:6]]
    assert len(listed) == 5 and all(re.search(r"\u00b7 \d+$", c) for c in listed)
    assert any("week2\\_airflow\\_orchestration.md" in c for c in listed)


def test_a_question_gets_a_cited_answer(monkeypatch):
    fake = FakeModel([call("idempotency"), say(f"A task is idempotent if running it twice gives the same result. {CITE}")])
    install(monkeypatch, fake.chat)
    at = new_app()
    at.chat_input[0].set_value("What is idempotency?").run()
    assert not at.exception
    assert any(":gray-badge[1]" in m.value for m in at.markdown)         # numbered marker in the text
    assert not any(CITE in m.value for m in at.markdown)                 # no raw inline citation on screen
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
    assert len(at.segmented_control) == 0   # stopped before the views


def test_the_weak_match_gate_defaults_on_for_sample_notes_and_off_for_uploads():
    at = new_app()
    assert at.sidebar.checkbox(key="gate-Sample notes (fictional DS 301)").value is True
    from workspace import build_workspace
    at.session_state["upload_ws"] = build_workspace("sample_notes")   # as if uploaded
    at.sidebar.radio(key="source").set_value("My own notes").run()
    assert not at.exception
    assert at.sidebar.checkbox(key="gate-My own notes").value is False


def test_uploaded_notes_get_the_same_home_screen_with_starter_questions_from_their_titles():
    at = new_app()
    from workspace import build_workspace
    at.session_state["upload_ws"] = build_workspace("sample_notes")
    at.sidebar.radio(key="source").set_value("My own notes").run()
    assert not at.exception, at.exception
    assert any('class="stats"' in m.value for m in at.markdown)
    labels = [b.label for b in at.button if b.key and b.key.startswith("example")]
    assert len(labels) == 3 and all(l.startswith("What do my notes say about ") for l in labels)
    assert len(set(labels)) == 3


def test_the_file_list_offers_a_text_preview_and_downloads():
    at = new_app()
    assert any(e.label == "Files (5)" for e in at.sidebar.expander)
    assert len(at.get("download_button")) == 5
    at.sidebar.selectbox(key="preview").set_value("week2_airflow_orchestration.md").run()
    assert not at.exception, at.exception
    assert any("Idempotency" in m.value for m in at.sidebar.markdown)
    assert any("idempotent" in t.value.lower() for t in at.sidebar.get("text"))


def test_uploaded_files_come_back_from_this_sessions_copy(tmp_path):
    from workspace import build_workspace
    at = new_app()
    at.session_state["upload_ws"] = build_workspace("sample_notes")
    at.session_state["upload_bytes"] = {"week1_spark_basics.md": b"x"}
    at.sidebar.radio(key="source").set_value("My own notes").run()
    assert not at.exception, at.exception
    assert len(at.get("download_button")) == 1            # only the file that was actually uploaded


def test_starter_questions_for_a_slide_deck_use_the_slide_titles(tmp_path):
    import shutil
    from workspace import build_workspace
    shutil.copy("sample_notes/week5_sql_performance_slides.pdf", tmp_path)
    at = new_app()
    at.session_state["upload_ws"] = build_workspace(str(tmp_path))
    at.sidebar.radio(key="source").set_value("My own notes").run()
    assert not at.exception, at.exception
    labels = [b.label for b in at.button if b.key and b.key.startswith("example")]
    assert labels[1:] == ["What do my notes say about Reading a query plan?", "What do my notes say about Indexes?"]
    assert not any("key points" in l for l in labels)


def test_study_guide_tab_builds_a_cited_guide(monkeypatch):
    install(monkeypatch, content_fake)
    at = new_app()
    at.button(key="guide_go").click().run()
    assert not at.exception, at.exception
    text, metrics = at.session_state["guide"]
    assert "## Must know" in text and metrics["passed"] > 5
    assert all(l.endswith("]") for l in text.splitlines() if l.startswith("- "))


def test_study_guide_for_an_unmatched_topic_says_so(monkeypatch):
    install(monkeypatch, content_fake)
    at = new_app()
    at.text_input(key="guide_topic").set_value("kubernetes autoscaling")
    at.button(key="guide_go").click().run()
    assert "No section of your notes matches" in at.session_state["guide"][0]


def test_quiz_is_taken_and_scored(monkeypatch):
    install(monkeypatch, content_fake)
    at = new_app()
    at.slider(key="quiz_n").set_value(3)
    at.button(key="quiz_go").click().run()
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


# --- question types, grading and look ---------------------------------------------------------

def make_quiz(at, kind_label, n=3):
    at.slider(key="quiz_n").set_value(n)
    at.radio(key="quiz_kind").set_value(kind_label)
    at.button(key="quiz_go").click().run()
    assert not at.exception, at.exception
    return at.session_state["quiz"]


def test_pressing_make_a_quiz_again_asks_about_new_passages(monkeypatch):
    install(monkeypatch, content_fake)
    at = new_app()
    first = {i["evidence"] if "evidence" in i else i["question"] for i in make_quiz(at, "Multiple choice (one answer)", n=3)["items"]}
    at.button(key="quiz_go").click().run()
    assert not at.exception, at.exception
    second = {i["evidence"] if "evidence" in i else i["question"] for i in at.session_state["quiz"]["items"]}
    assert first and second and not first & second


def test_the_quiz_offers_every_question_type_and_explains_the_topic_box(monkeypatch):
    install(monkeypatch, content_fake)
    at = new_app()
    assert at.radio(key="quiz_kind").options == [
        "Multiple choice (one answer)", "Select all that apply", "Short answer", "Mixed"]
    assert "not an instruction" in at.text_input(key="quiz_topic").help
    assert at.text_input(key="quiz_topic").label == "Topic filter (optional)"


def test_select_all_is_right_only_when_exactly_the_right_boxes_are_ticked(monkeypatch):
    install(monkeypatch, content_fake)
    at = new_app()
    state = make_quiz(at, "Select all that apply")
    assert {i["kind"] for i in state["items"]} == {"multi"}
    version = state["version"]
    for i, item in enumerate(state["items"]):
        ticked = item["answers"] if i == 0 else item["answers"][:1]      # the last two are incomplete
        for letter in ticked:
            at.checkbox(key=f"q{version}-{i}-{letter}").check()
    at.button(key="quiz_check").click().run()
    assert not at.exception, at.exception
    assert any("Score: 1 / 3" in s.value for s in at.success)
    assert any("You picked:" in m.value for m in at.markdown)


def test_short_answers_are_graded_by_the_model_and_scored_separately(monkeypatch):
    install(monkeypatch, content_fake)
    GRADER_VERDICT["value"] = "partly"
    at = new_app()
    state = make_quiz(at, "Short answer")
    assert {i["kind"] for i in state["items"]} == {"short"}
    version = state["version"]
    for i, item in enumerate(state["items"]):
        at.text_area(key=f"q{version}-{i}").set_value(item["answer"])
    at.button(key="quiz_check").click().run()
    assert not at.exception, at.exception
    assert not at.success                                  # nothing in this quiz is marked by code
    assert any("graded by a model, which can be wrong): 1.5 / 3" in i.value for i in at.info)
    assert any("Model answer:" in m.value for m in at.markdown)
    assert any("partly" in str(g["grade"]["verdict"]) for g in state["grades"].values())
    GRADER_VERDICT["value"] = "correct"


def test_a_failing_grader_leaves_the_answer_ungraded_instead_of_crashing(monkeypatch):
    def chat(messages, **kw):
        if messages[0]["content"].startswith("You grade"):
            raise RuntimeError("grader down")
        return content_fake(messages, **kw)
    install(monkeypatch, chat)
    at = new_app()
    state = make_quiz(at, "Short answer", n=3)
    version = state["version"]
    at.text_area(key=f"q{version}-0").set_value(state["items"][0]["answer"])
    at.button(key="quiz_check").click().run()
    assert not at.exception, at.exception
    assert state["grades"][0]["grade"]["verdict"] == "ungraded"
    assert "grader down" not in state["grades"][0]["grade"]["feedback"]     # no raw error text
    assert any("Not graded" in m.value for m in at.markdown)


def test_a_blank_short_answer_is_marked_incorrect_without_asking_the_model(monkeypatch):
    calls = []

    def chat(messages, **kw):
        calls.append(messages[0]["content"][:9])
        return content_fake(messages, **kw)
    install(monkeypatch, chat)
    at = new_app()
    state = make_quiz(at, "Short answer", n=3)
    before = len(calls)
    at.button(key="quiz_check").click().run()
    assert "You grade" not in calls[before:] and all(g["grade"]["graded_by"] == "code" for g in state["grades"].values())


def test_a_mixed_quiz_has_all_three_kinds_and_scores_each_part(monkeypatch):
    install(monkeypatch, content_fake)
    at = new_app()
    state = make_quiz(at, "Mixed", n=6)
    assert {i["kind"] for i in state["items"]} == {"single", "multi", "short"}
    at.button(key="quiz_check").click().run()
    assert not at.exception, at.exception
    assert any("Score:" in s.value for s in at.success) and any("Short answers" in i.value for i in at.info)


def test_citations_become_numbered_markers_with_each_source_listed_once(monkeypatch):
    two = f"A task is idempotent if running it twice gives the same result. {CITE} Retries and backfills re-run tasks. {CITE}"
    install(monkeypatch, FakeModel([call("idempotency"), say(two)]).chat)
    at = new_app()
    at.chat_input[0].set_value("What is idempotency?").run()
    assert not at.exception, at.exception
    text = next(m.value for m in at.markdown if ":gray-badge[1]" in m.value and "idempotent" in m.value)
    assert text.count(":gray-badge[1]") == 2 and ":gray-badge[2]" not in text and "week2" not in text
    sources = [m.value for m in at.markdown if 'class="sources-label"' in m.value]
    assert len(sources) == 1 and sources[0].count('class="src"') == 1
    assert "<b>week2_airflow_orchestration.md</b>" in sources[0] and "Idempotency" in sources[0]


def test_a_verified_answer_gets_a_green_badge_a_refusal_an_orange_one(monkeypatch):
    install(monkeypatch, FakeModel([call("idempotency"), say(f"A task is idempotent if running it twice gives the same result. {CITE}")]).chat)
    at = new_app()
    at.chat_input[0].set_value("What is idempotency?").run()
    assert any(":green-badge[:material/verified: Citations verified]" in m.value for m in at.markdown)
    install(monkeypatch, FakeModel([call("idempotency"), say("I can't find this in your notes.")]).chat)
    at = new_app()
    at.chat_input[0].set_value("What is idempotency?").run()
    assert any(":orange-badge[:material/search_off: Not in your notes]" in m.value for m in at.markdown)
    assert not any("Citations verified" in m.value for m in at.markdown)


def test_an_unverified_answer_is_badged_and_keeps_its_raw_text(monkeypatch):
    uncited = say("Idempotent tasks are great.")
    install(monkeypatch, FakeModel([call("idempotency"), uncited, uncited]).chat)
    at = new_app()
    at.chat_input[0].set_value("What is idempotency?").run()
    assert any(":orange-badge[:material/warning: Not verified]" in m.value for m in at.markdown)
    assert not any("Citations verified" in m.value for m in at.markdown)
    assert any(m.value == "Idempotent tasks are great." for m in at.markdown)


def test_example_questions_are_offered_on_an_empty_chat_and_can_be_clicked(monkeypatch):
    install(monkeypatch, FakeModel([call("idempotency"), say(f"A task is idempotent if running it twice gives the same result. {CITE}")]).chat)
    at = new_app()
    assert [b.key for b in at.button if b.key.startswith("example")] == ["example0", "example1", "example2"]
    at.button(key="example0").click().run()
    assert not at.exception and len(at.session_state["history"]) == 1
    assert not [b for b in at.button if b.key.startswith("example")]     # the examples go away once there is a chat


def test_the_study_guide_is_shown_in_tiers_with_counts(monkeypatch):
    install(monkeypatch, content_fake)
    at = new_app()
    at.button(key="guide_go").click().run()
    assert not at.exception, at.exception
    assert [m.label for m in at.metric] == ["Must know", "If time", "Passed the checks"]
