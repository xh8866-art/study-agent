"""Live eval on slide decks built from the fictional sample notes.

    python deck_eval.py            # needs model credentials; writes docs/deck_eval.md

Each sample note file (Markdown, Word) becomes a PowerPoint deck: one slide per
section, the section heading as the slide title and its sentences as bullets.
The PDF slide deck is used as it is. The same 27 questions as `evals.py` are then
asked, so the right answer is known: a citation to slide "Idempotency" counts
as the right citation for the note section "Idempotency".

Be careful what this shows. The decks are made mechanically from prose, so
their bullets are full sentences, which is easier for keyword search than real
slides written as terse fragments. It tells you that the slide path works end to
end with a real model, not how well it does on your decks.
"""
import copy
import json
import re
import shutil
import tempfile
from collections import Counter
from pathlib import Path

from pptx import Presentation

import agent
import llm
import study_guide
from chunker import chunk_sections
from evals import JUDGE_MODEL, score_case, summarize_qa
from loader import load_folder
from quiz import LETTERS, generate_quiz, pick_chunks
from verify import CITATION
from workspace import build_workspace, not_used_lines

NOTES = Path("sample_notes")
BULLETS_PER_SLIDE = 5


def bullets_of(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        line = re.sub(r"^\s*([-*•]|\d+[.)])\s+", "", line).strip()
        out.extend(p for p in re.split(r"(?<=[.!?])\s+", line) if p.strip())
    return out


def build_decks(folder: Path) -> dict[str, str]:
    """Write one .pptx per Markdown/Word note file. Returns {deck citation: original citation}."""
    mapping = {}
    for src in sorted(NOTES.iterdir()):
        if src.suffix == ".pdf":
            shutil.copy(src, folder / src.name)
            continue
        prs = Presentation()
        deck_name = src.stem + ".pptx"
        for sec in load_folder_file(src):
            bullets = bullets_of(sec.text)
            for part, start in enumerate(range(0, len(bullets), BULLETS_PER_SLIDE)):
                slide = prs.slides.add_slide(prs.slide_layouts[1])
                slide.shapes.title.text = sec.location if part == 0 else f"{sec.location} (cont.)"
                body = slide.placeholders[1].text_frame
                chunk = bullets[start:start + BULLETS_PER_SLIDE]
                body.text = chunk[0]
                for b in chunk[1:]:
                    body.add_paragraph().text = b
                title = " ".join(re.sub(r"[\[\]>\n\r]+", " ", slide.shapes.title.text).split())[:60]   # as loader.py does
                mapping[f"{deck_name} > slide {len(prs.slides)}: {title}"] = f"{src.name} > {sec.location}"
        prs.save(folder / deck_name)
    return mapping


def load_folder_file(path: Path):
    tmp = Path(tempfile.mkdtemp())
    shutil.copy(path, tmp / path.name)
    secs = load_folder(tmp)
    shutil.rmtree(tmp)
    return secs


def to_original_labels(answer: str, mapping: dict[str, str]) -> str:
    """Rewrite slide citations back to the note-section they came from, for scoring only."""
    def swap(m):
        return f"[{mapping[m.group(1)]}]" if m.group(1) in mapping else m.group(0)
    return CITATION.sub(swap, answer or "")


def main() -> None:
    cases = json.loads(Path("evalset.json").read_text())
    work = Path(tempfile.mkdtemp(prefix="deck-eval-"))
    folder = work / "decks"
    folder.mkdir()
    mapping = build_decks(folder)
    ws = build_workspace(folder)
    n_slides = len(ws.chunks)

    print(f"{len(ws.sources)} decks, {n_slides} slides used, {len(ws.units)} study units", flush=True)
    rows = []
    for i, case in enumerate(cases, 1):
        print(f"  [{i}/{len(cases)}] {case['id']}: {case['question']}", flush=True)
        # gate off: this is how uploaded notes are run in the app and the terminal
        res = agent.run(case["question"], db_path=ws.db_path, min_score=None, log_path=None)
        mapped = copy.copy(res)
        mapped.answer = to_original_labels(res.answer, mapping)
        row = score_case(case, mapped)
        row["answer"] = res.answer or ""       # keep the real slide citations in the record
        rows.append(row)
    qa = summarize_qa(rows)

    print("study guide...", flush=True)
    guide = study_guide.generate_guide(ws.units)
    gm = study_guide.guide_metrics(guide)
    print("judged sample...", flush=True)
    judge = study_guide.judge_sample(guide, ws.units)
    print("quiz...", flush=True)
    quiz = generate_quiz(pick_chunks(ws.units, 10), per_chunk=1)

    original = json.loads(Path("docs/eval_cases.json").read_text())
    orig = summarize_qa(original)
    pct = lambda a, b: f"{a}/{b}" + (f" ({a / b:.0%})" if b else "")
    fails = [r for r in rows if not r["passed"]]
    slide_cites = sum(any(".pptx > slide" in c for c in CITATION.findall(r["answer"])) for r in rows if r["type"] != "out_of_scope")
    letters = Counter(q["answer"] for q in quiz.items)
    out = ["# Slide-deck eval (live model)", "",
           f"Agent model `{llm.default_model()}`, judge `{JUDGE_MODEL}`. One run at temperature 0, so treat differences of a case "
           "or two as noise. `python deck_eval.py` reproduces it.", "",
           "**Read this first.** The decks were made mechanically from the fictional sample notes: one slide per section, the "
           "sentences as bullets. They are easier for keyword search than real slides, which are usually terse fragments. "
           "This shows that the slide path works end to end with a real model, not how it will do on your own decks.", "",
           "## 1. Questions answered from the decks", "",
           f"{len(ws.sources)} files, {n_slides} slides used, {len(ws.not_used)} not used. The relevance gate is off, "
           "as it is for uploaded notes. The same 27 questions as `docs/eval_results.md`.", "",
           "| Question type | Slides | Same questions on the original notes |", "|---|---|---|"]
    for kind in ("answerable", "partial", "out_of_scope"):
        out.append(f"| {kind} | {pct(qa['by_type'][kind]['passed'], qa['by_type'][kind]['n'])} | "
                   f"{pct(orig['by_type'][kind]['passed'], orig['by_type'][kind]['n'])} |")
    out += [f"| **all** | **{pct(qa['passed'], qa['total'])}** | **{pct(orig['passed'], orig['total'])}** |", "",
            f"Runs ending `unverified`: {qa['unverified']}. Needed a corrective revision: {qa['needed_revision']}. "
            f"Answers that cite a slide: {slide_cites}. Average tokens per question: {qa['avg_tokens']}. "
            f"Unneeded \"the notes do not cover...\" sentences on answerable questions: "
            f"{qa['disclaimers_on_answerable']}/{qa['answerable_answered']}.", ""]
    if fails:
        out += ["Failures:", ""] + [f"- `{r['id']}` ({r['type']}): {r['question']}  \n  {r['reason']}" for r in fails] + [""]
    out += ["## 2. Study guide from the decks", "",
            f"- {n_slides} slides became **{len(ws.units)} study units**, so the guide needed {len(ws.units)} model calls.",
            f"- {gm['passed']} of {gm['attempted']} generated points passed the checks: {gm['must']} must know, {gm['later']} if time"
            + (f" (length cap applied: {gm['cut']})." if gm["cut"] else " (under the length cap)."),
            f"- A second model judged a sample of {judge['judged']} points: **{pct(judge['supported'], judge['judged'])} supported**"
            + (f", {judge['unclear']} unclear" if judge["unclear"] else "") + ".", ""]
    out += [f"- Sample points that were NOT supported: " + "; ".join(f"\"{u['point']}\"" for u in judge["unsupported"])
            if judge["unsupported"] else "", ""]
    out += ["## 3. Quiz from the decks", "",
            f"- Asked for 10 questions from {len(pick_chunks(ws.units, 10))} units: {len(quiz.items)} of {quiz.attempted} "
            f"generated questions passed every check; correct answers by letter "
            + " / ".join(f"{l}:{letters.get(l, 0)}" for l in LETTERS) + ".", ""]
    if ws.not_used:
        out += ["## 4. Slides not used", ""] + [f"- {l}" for l in not_used_lines(ws.not_used)] + [""]
    out += ["## Sample of the guide", ""] + study_guide.render_markdown(guide, "Study guide (slides)").splitlines()[:14]
    Path("docs/deck_eval.md").write_text("\n".join(x for x in out if x is not None) + "\n")
    Path("docs/deck_eval_cases.json").write_text(json.dumps(rows, indent=2) + "\n")
    ws.close()
    shutil.rmtree(work, ignore_errors=True)
    print(f"\nQA on slides: {qa['passed']}/{qa['total']}. Wrote docs/deck_eval.md")


if __name__ == "__main__":
    main()
