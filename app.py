"""Streamlit app: ask questions, build a study guide, take a practice quiz.

    streamlit run app.py

Everything shown is cited to the notes. The same code paths as the command-line
tools: agent.run, study_guide.generate_guide, quiz.generate_quiz.
"""
import os

import streamlit as st

import agent
import llm
import quiz
import study_guide
from tools import MIN_SCORE
from verify import REFUSAL
from workspace import (MAX_FILE_BYTES, MAX_FILES, MB, build_workspace, not_used_lines,
                       workspace_from_uploads)

SAMPLE_FOLDER = "sample_notes"
MODEL_CHOICES = ["databricks-llama-4-maverick", "databricks-meta-llama-3-3-70b-instruct", "gemini-2.5-flash"]
CREDENTIALS = {"databricks": ("DATABRICKS_HOST", "DATABRICKS_TOKEN"), "gemini": ("GEMINI_API_KEY",)}
UPLOAD_NOTICE = ("Files you upload are processed in this app's temporary storage and sent to the "
                 "selected model provider. If you use Gemini's free tier, Google may use prompts to improve "
                 "its models. Do not upload graded work or anything private unless your course's AI policy allows it.")


@st.cache_resource(show_spinner="Indexing the sample notes...")
def sample_workspace():
    return build_workspace(SAMPLE_FOLDER)


def missing_credentials(model: str) -> list[str]:
    return [k for k in CREDENTIALS[llm.provider_of(model)] if not os.environ.get(k)]


def sidebar():
    st.sidebar.header("Notes")
    source = st.sidebar.radio("Source", ["Sample notes (fictional DS 301)", "My own notes"], key="source")
    if source.startswith("Sample"):
        ws = sample_workspace()
    else:
        st.sidebar.warning(UPLOAD_NOTICE)
        files = st.sidebar.file_uploader(f"Up to {MAX_FILES} files, {MAX_FILE_BYTES // MB} MB each",
                                         type=["md", "txt", "pdf", "docx", "pptx"],
                                         accept_multiple_files=True, key="uploads")
        if st.sidebar.button("Use these notes", disabled=not files):
            old = st.session_state.pop("upload_ws", None)
            if old:
                old.close()
            st.session_state["upload_ws"] = workspace_from_uploads([(f.name, f.getvalue()) for f in files])
            st.session_state["history"] = []
        ws = st.session_state.get("upload_ws")
        if ws is None:
            st.info("Upload your notes in the sidebar, then press **Use these notes**.")
            st.stop()
    for skipped in ws.skipped:
        st.sidebar.warning(f"Skipped {skipped}")
    if not ws.chunks:
        st.error("No readable notes found.")
        st.stop()
    st.sidebar.caption(f"{len(ws.sources)} file(s), {len(ws.chunks)} sections: " + ", ".join(ws.sources))
    if ws.not_used:
        with st.sidebar.expander(f"{len(ws.not_used)} slide(s) or section(s) not used"):
            st.caption("These could not be searched or cited. Pictures and diagrams are not read (no OCR).")
            for line in not_used_lines(ws.not_used):
                st.write(line)
    if ws.flagged:
        st.sidebar.warning(f"{len(ws.flagged)} section(s) contain instruction-like text and are withheld "
                           "from the model: " + "; ".join(f["citation"] for f in ws.flagged))

    st.sidebar.header("Model")
    default = llm.default_model()
    choices = MODEL_CHOICES if default in MODEL_CHOICES else [default] + MODEL_CHOICES
    model = st.sidebar.selectbox("Model", choices, index=choices.index(default), key="model")
    missing = missing_credentials(model)
    if missing:
        st.sidebar.error(f"{llm.provider_of(model).title()} is not set up: missing {', '.join(missing)} in .env.")
    gate_default = source.startswith("Sample")
    gate = st.sidebar.checkbox("Refuse weak matches", value=gate_default, key=f"gate-{source}",
                               help=f"Refuses a question when the best search score is under {MIN_SCORE}. "
                                    "That number was calibrated on the sample notes only, so it is off by "
                                    "default for your own notes.")
    return ws, model, missing, (MIN_SCORE if gate else None)


# --- Ask -----------------------------------------------------------------------------

def show_answer(res) -> None:
    if res.status == "blocked":
        st.error("The safety check withheld this answer because it looked like it carried an injected payload.")
    elif res.status == "unverified":
        st.warning("I could not verify this answer against your notes, so treat it with care.")
        st.markdown(res.answer or "")
    elif res.status in ("step_limit", "token_limit"):
        st.warning("I stopped before finishing (step or token limit). Try a more specific question.")
    elif (res.answer or "").strip() == REFUSAL:
        st.info(res.answer)
    else:
        st.markdown(res.answer or "")
    for q in res.quarantined:
        st.caption(f"Withheld a passage as suspicious: {q['citation']} ({', '.join(q['reasons'])})")
    with st.expander("How this was answered"):
        st.write(f"Status: `{res.status}`. Tokens used: {res.tokens}.")
        for step in res.steps:
            if step["tool"] is None:
                st.write(f"Answer rejected and revised: {'; '.join(step['problems'])}")
            else:
                note = " (refused: weak match)" if step.get("gated") else ""
                st.write(f"Searched `{step['arguments']}` and found {len(step['result_ids'])} passage(s){note}.")
        if res.problems:
            st.write("Problems: " + "; ".join(res.problems))
        for chunk in res.retrieved.values():
            st.markdown(f"**{chunk['citation']}**")
            st.text(chunk["text"])


def ask_tab(ws, model, missing, min_score) -> None:
    history = st.session_state.setdefault("history", [])
    for item in history:
        with st.chat_message("user"):
            st.write(item["question"])
        with st.chat_message("assistant"):
            show_answer(item["result"])
    question = st.chat_input("Ask about your notes", disabled=bool(missing))
    if question:
        with st.chat_message("user"):
            st.write(question)
        with st.chat_message("assistant"):
            with st.spinner("Searching your notes..."):
                try:
                    res = agent.run(question[:1000], db_path=ws.db_path, model=model, min_score=min_score)
                except Exception as err:  # noqa: BLE001 - show provider/network errors, do not crash the page
                    st.error(f"The model call failed: {type(err).__name__}: {err}")
                    return
            show_answer(res)
        history.append({"question": question, "result": res})


# --- Study guide ---------------------------------------------------------------------

def guide_tab(ws, model, missing) -> None:
    st.write("A two-tier guide built from your notes. Every point is cited. "
             "The tiers are the model's judgement of each section on its own, so read them critically.")
    topic = st.text_input("Topic (leave empty for the whole notes)", key="guide_topic")
    if st.button("Build study guide", disabled=bool(missing), key="guide_go"):
        chunks, note = (study_guide.chunks_for_topic(topic, ws.units) if topic else (ws.units, ""))
        bar = st.progress(0.0, text="Reading sections...")
        try:
            result = study_guide.generate_guide(
                chunks, model=model, topic=topic.strip(),
                progress=lambda d, t: bar.progress(d / max(t, 1), text=f"Section {d} of {t}"))
        except Exception as err:  # noqa: BLE001
            bar.empty()
            st.error(f"The model call failed: {type(err).__name__}: {err}")
            return
        bar.empty()
        result.note = note
        st.session_state["guide"] = (study_guide.render_markdown(result, f"Study guide: {topic}" if topic else "Study guide"),
                                     study_guide.guide_metrics(result))
    if "guide" in st.session_state:
        text, m = st.session_state["guide"]
        st.markdown(text)
        st.caption(f"{m['passed']} of {m['attempted']} generated points passed the checks; "
                   f"{m['skipped']} section(s) skipped as suspicious.")
        st.download_button("Download as Markdown", text, file_name="study_guide.md")


# --- Quiz ----------------------------------------------------------------------------

def quiz_tab(ws, model, missing) -> None:
    st.write("Multiple-choice questions written from your notes. Each answer comes with the quote that proves it.")
    n = st.slider("Number of questions", 3, 10, 5, key="quiz_n")
    topic = st.text_input("Topic (leave empty to sample the whole notes)", key="quiz_topic")
    if st.button("Make a quiz", disabled=bool(missing), key="quiz_go"):
        pool, note = (study_guide.chunks_for_topic(topic, ws.units) if topic else (ws.units, ""))
        if note:
            st.info(note)
        else:
            bar = st.progress(0.0, text="Writing questions...")
            try:
                res = quiz.generate_quiz(
                    quiz.pick_chunks(pool, n), per_chunk=1, model=model,
                    progress=lambda d, t: bar.progress(d / max(t, 1), text=f"Passage {d} of {t}"))
            except Exception as err:  # noqa: BLE001
                bar.empty()
                st.error(f"The model call failed: {type(err).__name__}: {err}")
                return
            bar.empty()
            st.session_state["quiz"] = {"items": res.items[:n], "version": st.session_state.get("quiz", {}).get("version", 0) + 1,
                                        "checked": False}
    state = st.session_state.get("quiz")
    if not state:
        return
    if not state["items"]:
        st.warning("No question passed the checks. Try again or pick a broader topic.")
        return
    version = state["version"]
    for i, item in enumerate(state["items"]):
        st.markdown(f"**{i + 1}. {item['question']}**")
        st.radio("Answer", list(quiz.LETTERS), index=None, key=f"q{version}-{i}", label_visibility="collapsed",
                 format_func=lambda letter, it=item: f"{letter}) {it['options'][letter]}")
    if st.button("Check answers", key="quiz_check"):
        state["checked"] = True
    if state["checked"]:
        score = 0
        for i, item in enumerate(state["items"]):
            picked = st.session_state.get(f"q{version}-{i}")
            right = picked == item["answer"]
            score += right
            icon = "✅" if right else "❌"
            st.markdown(f"{icon} **{i + 1}.** Answer: **{item['answer']}) {item['options'][item['answer']]}**  \n"
                        f"Evidence: \"{item['evidence']}\" [{item['citation']}]")
        st.success(f"Score: {score} / {len(state['items'])}")


def main() -> None:
    st.set_page_config(page_title="Study agent", page_icon="📚", layout="wide")
    st.title("📚 Study agent")
    st.caption("Answers, study guides and quizzes from your own notes, cited to the source. "
               f"If the notes do not say, it says so: \"{REFUSAL}\"")
    ws, model, missing, min_score = sidebar()
    ask, guide, quiz_ = st.tabs(["Ask", "Study guide", "Quiz"])
    with ask:
        ask_tab(ws, model, missing, min_score)
    with guide:
        guide_tab(ws, model, missing)
    with quiz_:
        quiz_tab(ws, model, missing)


main()
