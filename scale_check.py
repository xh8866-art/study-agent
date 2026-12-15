"""Offline check of how the app copes with a big slide deck. No model calls.

    python scale_check.py          # writes docs/slide_decks.md

Builds synthetic 150-slide decks, loads them the way the app does, and
measures: load time, what is skipped and why, how many study units (and so
model calls) a guide needs, how often search finds the right slide, and what the
50 MB limit does. The deck is synthetic, so the search numbers are a best case
(every slide has distinctive vocabulary), not a measure of real decks.
"""
import io
import os
import random
import tempfile
import time
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.util import Inches

import workspace
from tools import MIN_SCORE, search_notes_detailed
from workspace import build_workspace, not_used_lines, workspace_from_uploads

TOPICS = {  # topic -> twelve concepts, each becomes one slide
    "Spark": "partition shuffle executor driver broadcast lineage checkpoint skew salting accumulator cache serializer".split(),
    "Airflow": "dag operator sensor xcom backfill catchup trigger pool hook scheduler executor worker".split(),
    "Modeling": "grain factless surrogate conformed bridge junk degenerate snowflake rollup outrigger hierarchy lookup".split(),
    "Quality": "completeness uniqueness timeliness validity referential anomaly profiling contract freshness volume lineage quarantine".split(),
    "SQL": "index cardinality predicate sargable hashjoin mergejoin cte window partitioning covering statistics planner".split(),
    "Streaming": "watermark offset consumer producer compaction retention rebalance exactlyonce windowing latency throughput idempotent".split(),
    "Storage": "parquet orc columnar compression dictionary rowgroup bloom zonemap delta manifest vacuum snapshot".split(),
    "Governance": "catalog steward masking retention consent audit classification residency owner glossary access policy".split(),
}
FILLER = ["is covered in this unit", "matters when jobs are rerun", "is easy to misconfigure", "changes how cost grows",
          "interacts with retries", "should be monitored in production"]


def photo(kb: int) -> io.BytesIO:
    """An incompressible picture, so the deck gets realistically large."""
    side = int((kb * 1024 / 3) ** 0.5)
    img = Image.frombytes("RGB", (side, side), os.urandom(side * side * 3))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return buf


def build_deck(path: Path, picture_kb: int = 0, seed: int = 7) -> dict:
    """150 slides: 96 concept slides, section headers, agendas, tables, images, hidden spares."""
    rng = random.Random(seed)
    prs = Presentation()
    truth = {}        # slide number -> (topic, concept)
    n = 0
    for topic, concepts in TOPICS.items():
        n += 1
        s = prs.slides.add_slide(prs.slide_layouts[5])               # section header, title only
        s.shapes.title.text = topic
        for concept in concepts:
            n += 1
            s = prs.slides.add_slide(prs.slide_layouts[1])
            s.shapes.title.text = f"{topic}: {concept}"
            body = s.placeholders[1].text_frame
            body.text = f"{concept} {rng.choice(FILLER)} in {topic}"
            for _ in range(rng.randint(2, 4)):
                body.add_paragraph().text = f"{concept} {rng.choice(FILLER)}; see {topic} {rng.choice(concepts)}"
            if rng.random() < 0.4:
                s.notes_slide.notes_text_frame.text = f"Say why {concept} matters for {topic} jobs and give one example."
            if picture_kb:
                s.shapes.add_picture(photo(picture_kb), Inches(6), Inches(4), Inches(2), Inches(2))
            truth[n] = (topic, concept)
    while n < 150:           # image-only figures and hidden spare slides, as real decks have
        n += 1
        if n % 3:
            s = prs.slides.add_slide(prs.slide_layouts[5])
            s.shapes.add_picture(photo(max(picture_kb, 40)), Inches(1), Inches(2), Inches(3), Inches(3))
        else:
            s = prs.slides.add_slide(prs.slide_layouts[1])
            s.shapes.title.text = "Spare slide"
            s.placeholders[1].text_frame.text = "Kept in the file but hidden when presenting, with enough words to count as text"
            s._element.set("show", "0")
    prs.save(path)
    return truth


def hit_rates(ws, truth, gated: bool) -> dict:
    """Top-1 / top-3 for specific queries, and top-4 for vague ones, among all 150 slides."""
    min_score = MIN_SCORE if gated else None
    by_number = {c.id: int(c.location.split()[1].rstrip(":")) for c in ws.chunks}
    specific = vague = top1 = top3 = vague_hit = refused = 0
    misses = []
    for number, (topic, concept) in truth.items():
        res = search_notes_detailed(f"what does {concept} do in {topic}", k=4, db_path=ws.db_path, min_score=min_score)
        found = [by_number[r["id"]] for r in res["results"]]
        specific += 1
        refused += res["gated"]
        top1 += found[:1] == [number]
        top3 += number in found[:3]
        if number not in found[:3]:
            misses.append(f"what does {concept} do in {topic}")
    for topic in TOPICS:
        res = search_notes_detailed(f"{topic} jobs", k=4, db_path=ws.db_path, min_score=min_score)
        vague += 1
        vague_hit += any(truth.get(by_number[r["id"]], ("",))[0] == topic for r in res["results"])
    return {"specific": specific, "top1": top1, "top3": top3, "refused": refused, "vague": vague, "vague_hit": vague_hit,
            "misses": misses}


def main() -> None:
    lines = ["# Slide-deck scale check", "",
             "Offline, no model calls, on **synthetic** 150-slide decks (`python scale_check.py`). It checks loading, "
             "grouping, search and limits. It does **not** measure answer, guide or quiz quality on real slides, "
             "which needs a live model and real decks.", ""]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        folder = tmp / "notes"
        folder.mkdir()
        truth = build_deck(folder / "lecture.pptx")
        size = (folder / "lecture.pptx").stat().st_size
        start = time.time()
        ws = build_workspace(folder)
        load_s = time.time() - start
        reasons = {}
        for _, reason, locs in workspace.group_not_used(ws.not_used):
            reasons[reason] = reasons.get(reason, 0) + len(locs)
        words = [len(c.text.split()) for c in ws.chunks]
        units = len(ws.units)
        lines += ["## 1. Loading a 150-slide .pptx", "",
                  f"- File size {size / 1e6:.2f} MB; loaded, chunked and indexed in {load_s:.1f} s.",
                  f"- Slides used: {len(ws.chunks)} of 150 (average {sum(words) / len(words):.0f} words each).",
                  "- Not used, and reported in the app: " + "; ".join(f"{n} x {r}" for r, n in reasons.items()) + ".", ""]
        ng = hit_rates(ws, truth, gated=False)
        gt = hit_rates(ws, truth, gated=True)
        lines += ["## 2. Study units and model calls", "",
                  f"- {len(ws.chunks)} slides are grouped into **{units} study units** "
                  f"(about {sum(words) / units:.0f} words each).",
                  f"- A whole-deck study guide makes one call per unit: **about {units} calls**, not {len(ws.chunks)}. "
                  "At the roughly 2 s per call measured on Databricks for the sample notes, that is about "
                  f"{units * 2.3 / 60:.1f} minutes. Not measured on this deck.",
                  "- A 10-question quiz samples about 13 units: about 13 calls. One question in the Ask tab is 2 to 3 calls.",
                  f"- The guide is capped at {40} must-know and {60} if-time points, spread evenly across the deck.", "",
                  "## 3. Does search find the right slide? (best case)", "",
                  f"Each of the {ng['specific']} concept slides was asked about as \"what does CONCEPT do in TOPIC\", among all "
                  f"{len(ws.chunks)} slides. Every slide has its own distinctive word, so this is **easier than a real deck**.", "",
                  "| | Right slide first | Right slide in top 3 | Refused as a weak match |", "|---|---|---|---|",
                  f"| Relevance gate off (the default for your own notes) | {ng['top1']}/{ng['specific']} | {ng['top3']}/{ng['specific']} | n/a |",
                  f"| Gate on (tuned for the sample notes, {MIN_SCORE}) | {gt['top1']}/{gt['specific']} | {gt['top3']}/{gt['specific']} | **{gt['refused']}/{gt['specific']}** |",
                  "",
                  f"Vague questions (\"TOPIC jobs\", {ng['vague']} topics) returned a slide from the right topic in the top 4 "
                  f"for {ng['vague_hit']}/{ng['vague']}.", "",
                  f"The gate refused {gt['refused']} of {gt['specific']} good questions on this deck. Its threshold ({MIN_SCORE}) "
                  "was tuned on the sample notes, and search scores depend on the notes being searched, so a number that fits "
                  "one set of notes can be wrong for another. That is why it is off by default for uploads.", ""]
        if ng["misses"]:
            lines += ["Questions where the right slide was not in the top 3: " + "; ".join(f"\"{q}\"" for q in ng["misses"]) + ". "
                      "A miss like this usually comes from a word that, after stemming, also appears in many other slides "
                      "(here every slide's filler text contains \"covered\", which shares a stem with the concept \"covering\"). "
                      "Keyword search cannot tell them apart.", ""]
        ws.close()

        # size limits, with real pictures
        big = tmp / "big"
        big.mkdir()
        t = time.time()
        build_deck(big / "pictures.pptx", picture_kb=330)
        big_size = (big / "pictures.pptx").stat().st_size
        make_s = time.time() - t
        t = time.time()
        ws = workspace_from_uploads([("pictures.pptx", (big / "pictures.pptx").read_bytes())])
        up_s = time.time() - t
        accepted, msgs = bool(ws.chunks), ws.skipped
        ws.close()
        over = workspace_from_uploads([("huge.pptx", b"0" * (workspace.MAX_FILE_BYTES + 1))])
        over_msg = over.skipped
        over.close()
        lines += ["## 4. A picture-heavy deck and the 50 MB limit", "",
                  f"- A 150-slide deck with a photo on most slides: **{big_size / 1e6:.0f} MB**. Through the same path as an "
                  f"upload (type, size and readability checks, then indexing) it took {up_s:.1f} s and "
                  f"was {'accepted' if accepted else 'REJECTED: ' + str(msgs)}.",
                  f"- A file over the limit is refused with: \"{over_msg[0]}\".",
                  "- Pictures are never read, so a diagram's content is not searchable (no OCR).", ""]
    lines += ["## What this does not show", "",
              "- Quality of answers, guides or quizzes from real slides. Terse bullets with repeated terminology are harder for "
              "keyword search than this synthetic deck.",
              "- Behaviour with slides exported from Google Slides or Keynote, or with unusual layouts. PDF decks work through the "
              "page loader, and a PDF page with no text layer is skipped like an image slide.", ""]
    Path("docs/slide_decks.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
