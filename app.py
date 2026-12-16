"""Streamlit app: ask questions, build a study guide, take a practice quiz.

    streamlit run app.py

Everything shown is cited to the notes. The same code paths as the command-line
tools: agent.run, study_guide.generate_guide, quiz.generate_quiz.
"""
import html
import os
import re
from collections import Counter
from pathlib import Path

import streamlit as st

import agent
import llm
import quiz
import study_guide
from display import badge_text, number_citations
from tools import MIN_SCORE
from verify import CITATION, REFUSAL
from workspace import (MAX_FILE_BYTES, MAX_FILES, MB, build_workspace, not_used_lines,
                       workspace_from_uploads)

SAMPLE_FOLDER = "sample_notes"
MODEL_CHOICES = ["databricks-llama-4-maverick", "databricks-meta-llama-3-3-70b-instruct", "gemini-2.5-flash"]
CREDENTIALS = {"databricks": ("DATABRICKS_HOST", "DATABRICKS_TOKEN"), "gemini": ("GEMINI_API_KEY",)}
EXAMPLE_QUESTIONS = ["What is idempotency and why does it matter for retries?",
                     "What is the difference between a transformation and an action in Spark?",
                     "Why are columnar formats fast for analytic queries?"]
GRADE_LABELS = {"correct": ("green", "Correct", 1.0), "partly": ("orange", "Partly correct", 0.5),
                "incorrect": ("red", "Incorrect", 0.0), "ungraded": ("gray", "Not graded", 0.0)}
UPLOAD_NOTICE = ("Files you upload are processed in this app's temporary storage and sent to the "
                 "selected model provider. If you use Gemini's free tier, Google may use prompts to improve "
                 "its models. Do not upload graded work or anything private unless your course's AI policy allows it.")


VIEWS = ["Ask", "Study guide", "Quiz"]
VIEW_KEYS = {"Ask": "view-ask", "Study guide": "view-guide", "Quiz": "view-quiz"}

# Colours, fonts and radii live in .streamlit/config.toml (light and dark). This is the one block of
# CSS for what the theme cannot express. It uses translucent greys and no hard-coded colours, so it
# follows whichever theme is active.
STYLE = """
<style>
/* One block of CSS, grouped by area. Colours are translucent greys or theme variables so light and dark both work. */
:root { --accent: #14B8A6; }   /* one mid teal that reads on both backgrounds: the menu's theme switch does not rerun the script */
.block-container { max-width: 860px; padding-top: 3rem; padding-bottom: 4rem; }
.stApp { line-height: 1.65; }
h1, h2, h3, h4 { letter-spacing: -.015em; }
[data-testid="stDeployButton"], .stAppDeployButton, [data-testid="stToolbarActions"], footer { display: none !important; }   /* not stToolbar: it holds the button that reopens the sidebar */

/* header: name, one line, hairline */
.app-header { display: flex; align-items: baseline; gap: .9rem; flex-wrap: wrap;
              padding-bottom: .6rem; margin-bottom: .4rem; }
.app-title { font-size: 1.45rem; font-weight: 750; letter-spacing: -.025em; }
.app-title::before { content: ""; display: inline-block; width: .62rem; height: .62rem; border-radius: .18rem;
                     background: var(--accent); margin-right: .6rem; vertical-align: .12rem; }
.app-sub { opacity: .6; font-size: .93rem; }

/* view switcher: underlined tabs */
[data-testid="stButtonGroup"] { margin-bottom: .8rem; border-bottom: 1px solid rgba(128,128,128,.22); gap: .2rem; }
[data-testid="stButtonGroup"] button { padding: .5rem 1.1rem; font-weight: 600; border: none !important; border-radius: 0 !important;
    background: transparent !important; box-shadow: none !important; opacity: .6; border-bottom: 2px solid transparent !important;
    margin-bottom: -1px; transition: opacity .15s, border-color .15s; }
[data-testid="stButtonGroup"] button:hover { opacity: 1; }
[data-testid="stButtonGroup"] button[aria-checked="true"] { opacity: 1; font-weight: 700; border-bottom-color: var(--accent) !important; }

/* chat: the question is a quiet pill, the answer is a card */
[data-testid="stChatMessageAvatarUser"], [data-testid="stChatMessageAvatarAssistant"] { display: none; }
[data-testid="stChatMessage"] { padding: 0; background: transparent; gap: 0; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { margin: 1.6rem 0 .5rem; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) p { font-size: 1.12rem; font-weight: 650; letter-spacing: -.01em; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) > div:last-child {
    border: 1px solid rgba(128,128,128,.24); border-radius: 1rem; padding: 1.1rem 1.3rem 1rem;
    background: rgba(128,128,128,.045); box-shadow: 0 1px 2px rgba(0,0,0,.04); animation: rise .25s ease-out; }
@keyframes rise { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
[data-testid="stChatMessage"] [data-testid="stExpander"] { margin-top: .7rem; }

/* chat box */
[data-testid="stChatInput"] { border-radius: 1rem; box-shadow: 0 2px 12px rgba(0,0,0,.08); transition: box-shadow .15s, border-color .15s; }
[data-testid="stChatInput"]:focus-within { border-color: var(--accent); box-shadow: 0 2px 16px rgba(0,0,0,.12); }

/* sources: numbered chips, each source once */
.sources-label { font-size: .72rem; letter-spacing: .09em; text-transform: uppercase; opacity: .55; margin: 1.1rem 0 .4rem; font-weight: 600; }
.src { display: inline-flex; align-items: center; gap: .5rem; margin: 0 .45rem .45rem 0; padding: .28rem .7rem .28rem .35rem;
       border: 1px solid rgba(128,128,128,.28); border-radius: 999px; font-size: .84rem; }
.src .n { display: inline-flex; align-items: center; justify-content: center; min-width: 1.35rem; height: 1.35rem; border-radius: 999px;
          background: rgba(128,128,128,.2); font-size: .75rem; font-weight: 700; }
.src .sec { opacity: .65; }

/* empty state */
.hero-title { font-size: 1.9rem; font-weight: 750; letter-spacing: -.03em; line-height: 1.2; margin: .6rem 0 .3rem; }
.hero-sub { opacity: .62; margin-bottom: 1.3rem; }
.stats { display: flex; gap: .7rem; flex-wrap: wrap; margin-bottom: 1.6rem; }
.stat { border: 1px solid rgba(128,128,128,.24); border-radius: .85rem; padding: .6rem 1rem; min-width: 7.5rem; }
.stat b { display: block; font-size: 1.35rem; letter-spacing: -.02em; font-variant-numeric: tabular-nums; }
.stat span { opacity: .6; font-size: .8rem; text-transform: uppercase; letter-spacing: .07em; }
[class*="st-key-example"] button { min-height: 5rem; text-align: left; justify-content: flex-start; border-radius: .9rem;
                                   padding: .8rem 1rem; border: 1px solid rgba(128,128,128,.28); background: transparent; transition: transform .15s, border-color .15s; }
[class*="st-key-example"] button:hover { border-color: var(--accent); transform: translateY(-1px); }
[class*="st-key-example"] button p { white-space: normal; text-align: left; font-weight: 500; }

/* study guide and quiz */
[data-testid="stMetric"] { background: rgba(128,128,128,.07); border: 1px solid rgba(128,128,128,.18); border-radius: .85rem; padding: .8rem 1.1rem; }
[data-testid="stMetricLabel"] { opacity: .7; }
[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 1rem; }
blockquote { border-left: 3px solid rgba(128,128,128,.45) !important; opacity: .85; }
.stButton > button, .stDownloadButton > button { font-weight: 600; border-radius: .7rem; }

/* guide tiers: an accent edge tells "must know" from "if time" */
.st-key-tier-0 { border-left: 3px solid var(--accent); border-radius: 1rem; }
.st-key-tier-1 { border-left: 3px solid rgba(128,128,128,.45); border-radius: 1rem; }

/* menu: keep only the theme switch */
[data-testid="stMainMenuItem-rerun"], [data-testid="stMainMenuItem-autoRerun"], [data-testid="stMainMenuItem-clearCache"],
[data-testid="stMainMenuItem-print"], [data-testid="stMainMenuItem-recordScreencast"], [data-testid="stMainMenuDivider"] { display: none !important; }

/* inputs, uploader, expanders: one radius and one soft border */
[data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div { border-radius: .7rem !important; border-color: rgba(128,128,128,.3) !important; }
[data-testid="stFileUploaderDropzone"] { border: 1px dashed rgba(128,128,128,.45); border-radius: 1rem; background: transparent; }
[data-testid="stExpander"] details { border-radius: .8rem; border-color: rgba(128,128,128,.24); }
[data-testid="stAlert"] { border-radius: .8rem; }

/* sidebar: quiet section labels */
[data-testid="stSidebar"] h2 { font-size: .74rem !important; letter-spacing: .1em; text-transform: uppercase; opacity: .6; font-weight: 650; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { overflow-wrap: break-word; line-height: 1.35; font-size: .8rem; }
[data-testid="stSidebar"] .stDownloadButton button { border: none; background: transparent; padding: .1rem .3rem; min-height: 1.8rem; }
.foot { opacity: .5; font-size: .75rem; text-align: center; margin: 1rem 0 .5rem; }
</style>
"""


def show_sources(sources: list[str]) -> None:
    """Each source once, numbered to match the markers."""
    if not sources:
        return
    chips = []
    for i, cite in enumerate(sources, 1):
        file, _, section = cite.partition(" > ")
        chips.append(f'<span class="src"><span class="n">{i}</span><span><b>{html.escape(file)}</b> '
                     f'<span class="sec">\u203a {html.escape(section)}</span></span></span>')
    st.markdown('<div class="sources-label">Sources</div>' + "".join(chips), unsafe_allow_html=True)


def source_badges(text: str) -> None:
    """A row of source chips for every distinct [file > section] citation in `text`."""
    cites = list(dict.fromkeys(CITATION.findall(text or "")))
    if cites:
        st.markdown("  ".join(f":blue-badge[:material/description: {badge_text(c)}]" for c in cites))


def header() -> None:
    st.markdown('<div class="app-header"><span class="app-title">Study agent</span>'
                '<span class="app-sub">Answers cited to your own notes</span></div>', unsafe_allow_html=True)


@st.cache_resource(show_spinner="Indexing the sample notes...")
def sample_workspace():
    return build_workspace(SAMPLE_FOLDER)


def missing_credentials(model: str) -> list[str]:
    return [k for k in CREDENTIALS[llm.provider_of(model)] if not os.environ.get(k)]


def file_bytes(name: str, is_sample: bool, stored: dict) -> bytes | None:
    """The original file, for the download button: from the sample folder, or from this session's uploads."""
    if is_sample:
        path = Path(SAMPLE_FOLDER) / name
        return path.read_bytes() if path.is_file() else None
    return stored.get(name)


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
            # kept in this session only, so the file list can offer each file back for download
            st.session_state["upload_bytes"] = {Path(f.name.replace("\\", "/")).name: f.getvalue() for f in files}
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
    sections_per_file = Counter(c.source for c in ws.chunks)
    st.sidebar.caption(f"{len(ws.sources)} file(s), {len(ws.chunks)} sections")
    stored = st.session_state.get("upload_bytes", {}) if not source.startswith("Sample") else {}
    with st.sidebar.expander(f"Files ({len(ws.sources)})", expanded=len(ws.sources) <= 5):
        for n, name in enumerate(ws.sources):
            data = file_bytes(name, source.startswith("Sample"), stored)
            left, right = st.columns([8, 1], vertical_alignment="center", gap="small")
            left.caption(f"{badge_text(name)} \u00b7 {sections_per_file[name]}")
            if data is not None:
                right.download_button("", data, file_name=name, key=f"dl{n}", icon=":material/download:",
                                      help=f"Download {name}")
    shown = st.sidebar.selectbox("View the text the agent read", [None] + list(ws.sources), key="preview",
                                 format_func=lambda v: "Choose a file" if v is None else v)
    if shown:
        with st.sidebar.container(height=320, border=True):
            for c in ws.chunks:
                if c.source == shown:
                    st.markdown(f"**{badge_text(c.location)}**")
                    st.text(c.text)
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
    text = (res.answer or "").strip()
    sources: list[str] = []
    if res.status == "blocked":
        st.markdown(":red-badge[:material/block: Withheld]")
        st.error("The safety check withheld this answer because it looked like it carried an injected payload.")
    elif res.status == "unverified":
        st.markdown(":orange-badge[:material/warning: Not verified]")
        st.warning("I could not verify this answer against your notes, so treat it with care.")
        st.markdown(res.answer or "")
    elif res.status in ("step_limit", "token_limit"):
        st.markdown(":orange-badge[:material/pause_circle: Stopped early]")
        st.warning("I stopped before finishing (step or token limit). Try a more specific question.")
    elif text == REFUSAL:
        st.markdown(":orange-badge[:material/search_off: Not in your notes]")
        st.info(res.answer)
    else:
        shown, sources = number_citations(res.answer or "")
        st.markdown(shown)
        st.markdown(":green-badge[:material/verified: Citations verified] "
                    ":gray[Every sentence is cited, and each citation matches your notes.]")
        show_sources(sources)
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


def _title_of(chunk, repeated: set[str]) -> str | None:
    """A usable topic for a chunk: its section heading, or for slides and pages the first line of text.
    Rejects numbers, fragments, long sentences and lines repeated across pages (running headers)."""
    if not re.match(r"(?i)(page|slide|section)\b", chunk.location):
        return chunk.location.strip().rstrip(".:")
    line = chunk.text.strip().split("\n", 1)[0].strip().rstrip(".:")
    words = line.split()
    if not (1 <= len(words) <= 7 and 4 <= len(line) <= 60) or sum(ch.isalpha() for ch in line) < 4:
        return None
    return None if line.lower() in repeated else line


def suggested_questions(ws, n: int = 3) -> list[str]:
    """Starter questions for uploaded notes, built from their own titles (no model call), taken round
    robin across files. A file with no usable title gets "key points in <file>" instead."""
    seen = Counter(c.text.strip().split("\n", 1)[0].strip().lower() for c in ws.chunks)
    repeated = {line for line, k in seen.items() if k >= 3}
    per_file: dict[str, list[str]] = {}
    for c in ws.chunks:
        title = _title_of(c, repeated)
        if title and title not in per_file.setdefault(c.source, []):
            per_file[c.source].append(title)
    out: list[str] = []
    for round_ in range(n):
        for name in ws.sources:
            titles = per_file.get(name, [])
            if round_ < len(titles) and len(out) < n:
                out.append(f"What do my notes say about {titles[round_]}?")
    for name in ws.sources:
        if len(out) < n:
            out.append(f"What are the key points in {name}?")
    return list(dict.fromkeys(out))[:n]


def ask_tab(ws, model, missing, min_score, question: str | None) -> None:
    """`question` comes from the chat box, which main() places at page level so it stays pinned to the bottom."""
    history = st.session_state.setdefault("history", [])
    intro = st.empty()
    if not history:
        with intro.container():
            st.markdown('<div class="hero-title">What do you want to know?</div>'
                        '<div class="hero-sub">Answers come only from your notes, each one cited and checked by code.</div>'
                        f'<div class="stats"><div class="stat"><b>{len(ws.sources)}</b><span>files</span></div>'
                        f'<div class="stat"><b>{len(ws.chunks)}</b><span>sections</span></div>'
                        f'<div class="stat"><b>{len(ws.not_used)}</b><span>not used</span></div></div>',
                        unsafe_allow_html=True)
            examples = (EXAMPLE_QUESTIONS if st.session_state.get("source", "").startswith("Sample")
                        else suggested_questions(ws))
            cols = st.columns(max(len(examples), 1))
            for i, (col, example) in enumerate(zip(cols, examples)):
                if col.button(example, key=f"example{i}", disabled=bool(missing), use_container_width=True):
                    question = example
    for item in history:
        with st.chat_message("user"):
            st.write(item["question"])
        with st.chat_message("assistant"):
            show_answer(item["result"])
    if question:
        intro.empty()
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

def split_guide(text: str) -> tuple[str, dict[str, str]]:
    """The rendered guide as (title and intro, {tier heading: body})."""
    head, *rest = re.split(r"(?m)^## ", text)
    return head, {p.split("\n", 1)[0].strip(): (p.split("\n", 1) + [""])[1] for p in rest}


def guide_tab(ws, model, missing) -> None:
    st.write("A two-tier guide built from your notes. Every point is cited. "
             "The tiers are the model's judgement of each section on its own, so read them critically.")
    topic = st.text_input("Topic (leave empty for the whole notes)", key="guide_topic",
                          placeholder="For example: OLTP vs OLAP")
    if st.button("Build study guide", disabled=bool(missing), key="guide_go", type="primary"):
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
        shown, sources = number_citations(text)     # numbered for the screen; the download keeps full citations
        head, tiers = split_guide(shown)
        title = head.splitlines()[0].lstrip("# ").strip()
        left, right = st.columns([4, 1], vertical_alignment="center")
        left.subheader(title)
        right.download_button("Download", text, file_name="study_guide.md", icon=":material/download:",
                              use_container_width=True)
        if not tiers:
            st.markdown(shown.split("\n", 2)[-1])
        else:
            c1, c2, c3 = st.columns(3)
            c1.metric("Must know", m["must"])
            c2.metric("If time", m["later"])
            c3.metric("Passed the checks", f"{m['passed']} / {m['attempted']}")
            for k, (heading, body) in enumerate(tiers.items()):
                with st.container(border=True, key=f"tier-{k}"):
                    st.markdown(f"#### {':material/priority_high:' if heading == 'Must know' else ':material/schedule:'} {heading}")
                    st.markdown(body)
            if sources:
                with st.expander(f"Sources ({len(sources)})"):
                    show_sources(sources)
        st.caption(f"{m['passed']} of {m['attempted']} generated points passed the checks; "
                   f"{m['skipped']} section(s) skipped as suspicious.")


# --- Quiz ----------------------------------------------------------------------------

KIND_BY_LABEL = {label: kind for kind, label in quiz.KIND_LABELS.items()}
KIND_HINT = {"multi": "Select all that apply", "short": "Write a short answer"}


def show_question(item: dict, i: int, version: int) -> None:
    kind = item.get("kind", "single")
    with st.container(border=True):
        tags = f":gray-badge[Question {i + 1}]" + (f" :violet-badge[{KIND_HINT[kind]}]" if kind in KIND_HINT else "")
        st.markdown(tags)
        st.markdown(f"**{item['question']}**")
        if kind == "single":
            st.radio("Answer", list(quiz.LETTERS), index=None, key=f"q{version}-{i}", label_visibility="collapsed",
                     format_func=lambda letter, it=item: f"{letter}) {it['options'][letter]}")
        elif kind == "multi":
            for letter in quiz.LETTERS:
                st.checkbox(f"{letter}) {item['options'][letter]}", key=f"q{version}-{i}-{letter}")
        else:
            st.text_area("Your answer", key=f"q{version}-{i}", label_visibility="collapsed", height=90,
                         placeholder="Write your answer in your own words", max_chars=quiz.MAX_STUDENT_CHARS)


def picked_for(item: dict, i: int, version: int):
    kind = item.get("kind", "single")
    if kind == "multi":
        return [l for l in quiz.LETTERS if st.session_state.get(f"q{version}-{i}-{l}")]
    return st.session_state.get(f"q{version}-{i}")


def grade_short_answers(state: dict, model: str) -> None:
    """Grade each typed answer once (again only if it changed). A failure leaves that answer ungraded."""
    version = state["version"]
    for i, item in enumerate(state["items"]):
        if item.get("kind") != "short":
            continue
        text = (st.session_state.get(f"q{version}-{i}") or "").strip()
        done = state["grades"].get(i)
        if done and done["text"] == text:
            continue
        try:
            grade = quiz.grade_short(item, text, model=model)
        except Exception as err:  # noqa: BLE001
            grade = {"verdict": "ungraded", "graded_by": "model",
                     "feedback": f"The grader failed ({type(err).__name__}). Compare with the model answer yourself."}
        state["grades"][i] = {"text": text, "grade": grade}


def show_result(item: dict, i: int, version: int, state: dict) -> tuple[float, bool]:
    """Show one marked question. Returns (points, was marked by code)."""
    kind = item.get("kind", "single")
    with st.container(border=True):
        if kind == "short":
            grade = state["grades"][i]["grade"]
            color, label, points = GRADE_LABELS[grade["verdict"]]
            st.markdown(f":gray-badge[Question {i + 1}] :{color}-badge[{label}] :gray-badge[graded by a model, can be wrong]"
                        if grade["graded_by"] == "model" else f":gray-badge[Question {i + 1}] :{color}-badge[{label}]")
            st.markdown(f"**{item['question']}**")
            st.markdown(f"Your answer: {state['grades'][i]['text'] or '_(blank)_'}")
            st.markdown(f"{grade['feedback']}")
            st.markdown(f"**Model answer:** {item['answer']}")
            st.markdown(f"> “{item['evidence']}”")
            source_badges(f"[{item['citation']}]")
            return points, False
        picked = picked_for(item, i, version)
        right = quiz.mark_choice(item, picked)
        st.markdown(f":gray-badge[Question {i + 1}] " + (":green-badge[Correct]" if right else ":red-badge[Not quite]"))
        st.markdown(f"**{item['question']}**")
        if kind == "multi":
            st.markdown(f"You picked: **{', '.join(picked) or 'nothing'}**. "
                        f"Correct: **{', '.join(item['answers'])}**")
            for letter in item["answers"]:
                st.markdown(f"**{letter}) {item['options'][letter]}**  \n"
                            f"Evidence: \"{item['evidence'][letter]}\"")
        else:
            st.markdown(f"Answer: **{item['answer']}) {item['options'][item['answer']]}**  \n"
                        f"Evidence: \"{item['evidence']}\"")
        source_badges(f"[{item['citation']}]")
        return float(right), True


def pick_for_round(pool, n: int, kind: str, settings: tuple) -> list:
    """First quiz for these settings: the usual even spread. Each repeat press: new random passages, avoiding
    the ones already used, so "Make a quiz" again gives different questions instead of a cached copy."""
    seen = st.session_state.setdefault("quiz_seen", {})
    used = seen.setdefault(settings, set())
    rounds = st.session_state["quiz_rounds"] = st.session_state.get("quiz_rounds", 0) + 1
    picked = quiz.pick_chunks(pool, n, kind, avoid=used, seed=rounds if used else None)
    used.update(c.id for c in picked)
    return picked


def quiz_tab(ws, model, missing) -> None:
    st.write("Practice questions written from your notes. Every answer comes with the quote that proves it.")
    n = st.slider("Number of questions", 3, 10, 5, key="quiz_n")
    label = st.radio("Question type", list(KIND_BY_LABEL), key="quiz_kind", horizontal=True,
                        help="Choose how the questions are asked. Select-all questions are right only if every "
                             "correct option, and nothing else, is ticked. Short answers are graded by a model.")
    topic = st.text_input("Topic filter (optional)", key="quiz_topic", placeholder="For example: Parquet and columnar storage",
                          help="Picks which slides or sections the questions are drawn from, using the same search as "
                               "the study guide. It is not an instruction: choose the question type above.")
    if st.button("Make a quiz", disabled=bool(missing), key="quiz_go", type="primary"):
        pool, note = (study_guide.chunks_for_topic(topic, ws.units) if topic else (ws.units, ""))
        if note:
            st.info(note)
        else:
            bar = st.progress(0.0, text="Writing questions...")
            try:
                picked = pick_for_round(pool, n, KIND_BY_LABEL[label], (str(ws.db_path), topic.strip(), label, n))
                res = quiz.generate_quiz(
                    picked, per_chunk=1, model=model,
                    kind=KIND_BY_LABEL[label],
                    progress=lambda d, t: bar.progress(d / max(t, 1), text=f"Passage {d} of {t}"))
            except Exception as err:  # noqa: BLE001
                bar.empty()
                st.error(f"The model call failed: {type(err).__name__}: {err}")
                return
            bar.empty()
            st.session_state["quiz"] = {"items": res.items[:n], "version": st.session_state.get("quiz", {}).get("version", 0) + 1,
                                        "checked": False, "grades": {}}
    state = st.session_state.get("quiz")
    if not state:
        return
    if not state["items"]:
        st.warning("No question passed the checks. Try again or pick a broader topic.")
        return
    version = state["version"]
    answered = sum(1 for i, it in enumerate(state["items"]) if picked_for(it, i, version) not in (None, "", []))
    st.progress(answered / len(state["items"]), text=f"{answered} of {len(state['items'])} answered")
    for i, item in enumerate(state["items"]):
        show_question(item, i, version)
    if st.button("Check answers", key="quiz_check", type="primary"):
        state["checked"] = True
        if any(it.get("kind") == "short" for it in state["items"]):
            with st.spinner("Grading your short answers..."):
                grade_short_answers(state, model)
    if state["checked"]:
        st.divider()
        score = marked = 0
        short_points = short_total = 0.0
        for i, item in enumerate(state["items"]):
            points, by_code = show_result(item, i, version, state)
            if by_code:
                score += points
                marked += 1
            else:
                short_points += points
                short_total += 1
        if marked:
            st.success(f"Score: {int(score)} / {marked}")
        if short_total:
            st.info(f"Short answers (graded by a model, which can be wrong): {short_points:g} / {int(short_total)}")


def main() -> None:
    st.set_page_config(page_title="Study agent", page_icon=str(Path(__file__).parent / "assets" / "favicon.png"), layout="wide")
    st.markdown(STYLE, unsafe_allow_html=True)
    header()
    ws, model, missing, min_score = sidebar()
    # Switcher that reads as tabs. Every view is rendered on every run and the inactive ones are hidden
    # with CSS, as st.tabs does, so a half-finished quiz or a built guide survives a switch.
    picked = st.segmented_control("View", VIEWS, default="Ask", key="view", label_visibility="collapsed")
    view = picked or st.session_state.get("last_view", "Ask")   # clicking the active option clears it: keep the view
    st.session_state["last_view"] = view
    hidden = [f".st-key-{VIEW_KEYS[v]} {{ display: none; }}" for v in VIEWS if v != view]
    if view != "Ask":
        hidden.append('[data-testid="stBottom"] { display: none; }')   # the chat box belongs to Ask
    st.markdown(f"<style>{' '.join(hidden)}</style>", unsafe_allow_html=True)
    # Page level, not inside a view, so Streamlit pins it to the bottom of the window.
    question = st.chat_input("Ask about your notes", disabled=bool(missing))
    with st.container(key=VIEW_KEYS["Ask"]):
        ask_tab(ws, model, missing, min_score, question)
    with st.container(key=VIEW_KEYS["Study guide"]):
        guide_tab(ws, model, missing)
    with st.container(key=VIEW_KEYS["Quiz"]):
        quiz_tab(ws, model, missing)
    st.markdown('<div class="foot">Answers are checked by code against your notes. The model can still be wrong: '
                'check the cited source before you rely on it.</div>', unsafe_allow_html=True)


main()
