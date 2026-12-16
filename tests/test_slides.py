"""Slide decks: grouping into study units, the guide length cap, limits, and what the app reports."""
import pytest

import llm
import study_guide as sg
import workspace
from chunker import Chunk, group_units
from tests.decks import add_image_slide, add_text_slide, deck
from tests.test_app import content_fake, creds, new_app  # noqa: F401 - `creds` is an autouse fixture: the app needs credentials set
from workspace import build_workspace, group_not_used, not_used_lines, workspace_from_uploads


def slide(n, words=30, source="deck.pptx"):
    return Chunk(f"{source}#slide-{n}-0", source, f"slide {n}: T{n}", " ".join(f"w{n}x{i}" for i in range(words)))


# --- group_units --------------------------------------------------------------------------

def test_consecutive_slides_are_merged_up_to_the_word_target():
    units = group_units([slide(n) for n in range(1, 21)], target_words=100)    # 30 words each -> 3 per unit
    assert [u.location for u in units] == ["slides 1-3", "slides 4-6", "slides 7-9", "slides 10-12",
                                           "slides 13-15", "slides 16-18", "slides 19-20"]
    assert all(len(u.text.split()) <= 100 for u in units)
    assert len({u.id for u in units}) == len(units)


def test_no_text_is_lost_or_reordered_in_a_merge():
    slides = [slide(n) for n in range(1, 8)]
    merged = " ".join(" ".join(u.text.split()) for u in group_units(slides, target_words=100))
    assert merged == " ".join(" ".join(s.text.split()) for s in slides)


def test_a_single_slide_keeps_its_own_label_and_a_long_slide_stays_alone():
    units = group_units([slide(1, 30), slide(2, 300), slide(3, 30)], target_words=100)
    assert [u.location for u in units] == ["slide 1: T1", "slide 2: T2", "slide 3: T3"]


def test_pdf_pages_group_too_and_files_never_merge_together():
    pages = [Chunk(f"a.pdf#page-{n}-0", "a.pdf", f"page {n}", "word " * 30) for n in (1, 2, 4)]
    other = [slide(1, 30, "b.pptx")]
    units = group_units(pages + other, target_words=200)
    assert [(u.source, u.location) for u in units] == [("a.pdf", "pages 1-4"), ("b.pptx", "slide 1: T1")]


def test_sections_from_prose_files_pass_through_unchanged():
    prose = [Chunk("n.md#a-0", "n.md", "Caching", "text " * 40), Chunk("n.md#b-0", "n.md", "Partitions", "more " * 40)]
    assert group_units(prose) == prose


def test_a_prose_section_between_slides_splits_the_groups():
    mixed = [slide(1), Chunk("n.md#x-0", "n.md", "Intro", "word " * 30), slide(2, source="n.md")]
    assert [u.location for u in group_units(mixed)] == ["slide 1: T1", "Intro", "slide 2: T2"]


# --- guide length cap ------------------------------------------------------------------------

def test_spread_takes_items_evenly_and_in_order():
    assert sg.spread(list(range(10)), 5) == [0, 2, 4, 6, 8]
    assert sg.spread(list(range(10)), 10) == list(range(10)) and sg.spread([1, 2], 5) == [1, 2]


def uniq(i):
    """A distinct content word per unit, so points from different units are not near-duplicates."""
    return chr(97 + i // 26) + chr(97 + i % 26) + "qzv"


def numbered_chunks(n):
    return [Chunk(f"d.pptx#u{i}", "d.pptx", f"slides {i}-{i}", f"Stage {i} validates incoming records before loading "
                  f"and quarantines failures so the job stays idempotent on every retry number {i} today {uniq(i)} {uniq(i + 100)}")
            for i in range(1, n + 1)]


def two_point_fake(messages, tools=None, model=None, max_tokens=0, temperature=0.0):
    import json, re
    passage = messages[-1]["content"].split("<passage>\n")[1].split("\n</passage>")[0]
    n = re.search(r"Stage (\d+)", passage).group(1)
    ev = f"Stage {n} validates incoming records before loading"
    word = f"{uniq(int(n))} {uniq(int(n) + 100)}"
    points = [{"point": f"{ev} {word}", "importance": "core", "evidence": ev},
              {"point": f"Failures are quarantined in stage {n} {word}", "importance": "detail",
               "evidence": f"and quarantines failures so the job stays idempotent on every retry"}]
    return {"content": json.dumps({"points": points}), "tool_calls": [], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}


def test_a_long_guide_is_capped_with_an_even_spread_and_says_so(monkeypatch):
    monkeypatch.setattr(llm, "chat", two_point_fake)
    res = sg.generate_guide(numbered_chunks(20), max_must=5, max_later=8)
    assert len(res.must) == 5 and len(res.later) == 8
    assert res.cut == {"must": (5, 20), "later": (8, 20)}
    first_units = [int(p["citation"].split("slides ")[1].split("-")[0]) for p in res.must]
    assert first_units == [1, 5, 9, 13, 17]                      # spread across the deck, not the first five
    text = sg.render_markdown(res)
    assert "Length cap: showing 5 of 20 \"must know\" points and 8 of 20 \"if time\" points" in text
    assert sg.guide_metrics(res)["cut"] == res.cut


def test_a_guide_under_the_cap_is_untouched(monkeypatch):
    monkeypatch.setattr(llm, "chat", two_point_fake)
    res = sg.generate_guide(numbered_chunks(4))
    assert len(res.must) == 4 and res.cut == {} and "Length cap" not in sg.render_markdown(res)


def test_default_caps_leave_the_sample_guide_alone():
    assert sg.MAX_MUST >= 29 and sg.MAX_LATER >= 53   # the sample notes produced 29 and 53 points


# --- upload limits ---------------------------------------------------------------------------

def test_limits_are_50_mb_per_file_and_200_mb_in_total():
    assert workspace.MAX_FILE_BYTES == 50_000_000 and workspace.MAX_TOTAL_BYTES == 200_000_000


def test_the_old_ppt_format_gets_a_helpful_message():
    ws = workspace_from_uploads([("old.PPT", b"x")])
    try:
        assert "old .ppt format" in ws.skipped[0] and ".pptx or PDF" in ws.skipped[0]
    finally:
        ws.close()


def test_the_total_size_cap_stops_later_files(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, "MAX_FILE_BYTES", 10_000)
    monkeypatch.setattr(workspace, "MAX_TOTAL_BYTES", 16_000)
    body = ("# T\n\n" + "word " * 1500).encode()          # about 7.5 KB each
    ws = workspace_from_uploads([("a.md", body), ("b.md", body), ("c.md", body)])
    try:
        assert ws.sources == ["a.md", "b.md"]
        assert len(ws.skipped) == 1 and ws.skipped[0].startswith("c.md: would take the upload past") and "in total" in ws.skipped[0]
    finally:
        ws.close()


def test_the_streamlit_upload_limit_matches():
    text = open(".streamlit/config.toml").read()
    assert "maxUploadSize = 50" in text


# --- what was not used, reported -----------------------------------------------------------

@pytest.fixture
def mixed_deck(tmp_path):
    def extra(prs):
        for _ in range(12):
            add_image_slide(prs)
        add_text_slide(prs, "Agenda", ["Intro"])
    folder = tmp_path / "notes"
    folder.mkdir()
    deck(folder / "lecture.pptx", n_text=30, extra=extra)
    ws = build_workspace(folder)
    yield ws
    ws.close()


def test_the_workspace_lists_unused_slides_with_reasons(mixed_deck):
    reasons = {reason: len(locs) for _, reason, locs in group_not_used(mixed_deck.not_used)}
    assert reasons == {"no text, probably an image (OCR is not supported)": 12, "filler slide (thank you, questions, agenda)": 1}
    assert len(mixed_deck.chunks) == 30


def test_not_used_lines_collapse_many_slides_into_one_line(mixed_deck):
    lines = not_used_lines(mixed_deck.not_used, show=3)
    assert any(l.startswith("lecture.pptx: 12 not used (no text") and "slide 31, slide 32, slide 33 and 9 more" in l
               for l in lines)
    assert len(lines) == 2


def test_a_deck_becomes_a_handful_of_study_units(mixed_deck):
    assert len(mixed_deck.units) < len(mixed_deck.chunks) / 2
    assert all(u.location.startswith("slides ") for u in mixed_deck.units)


def test_the_app_shows_what_was_not_used_and_builds_the_guide_from_units(monkeypatch, mixed_deck):
    calls = []
    def counting(messages, **kw):
        calls.append(1)
        return content_fake(messages, **kw)
    monkeypatch.setattr(llm, "chat", counting)
    at = new_app()
    at.session_state["upload_ws"] = mixed_deck
    at.sidebar.radio(key="source").set_value("My own notes").run()
    assert not at.exception, at.exception
    expander = next(e for e in at.sidebar.expander if "not used" in e.label)
    assert "13 slide(s) or section(s) not used" in expander.label
    shown = " ".join(str(e.value) for e in expander if hasattr(e, "value"))
    assert "lecture.pptx: 12 not used (no text, probably an image" in shown and "Pictures and diagrams are not read" in shown
    at.button(key="guide_go").click().run()
    assert not at.exception, at.exception
    assert len(calls) == len(mixed_deck.units) and len(calls) < 15       # not one call per slide (30)


# --- how short a slide can be -----------------------------------------------------------------

def short_deck(tmp_path, *slides):
    from pptx import Presentation
    folder = tmp_path / "short"
    folder.mkdir()
    prs = Presentation()
    for title, bullets in slides:
        add_text_slide(prs, title, bullets)
    prs.save(folder / "d.pptx")
    return folder


def test_a_slide_needs_two_words_and_filler_slides_are_skipped(tmp_path):
    folder = short_deck(tmp_path,
                        ("Exam", ["Not cumulative"]),              # 3 words: a real one-line fact
                        ("Not cumulative", []),                    # 2 words: still a fact
                        ("Late", []),                              # 1 word
                        ("Questions?", ["Thank you"]),             # filler
                        ("Break", []))                             # filler
    ws = build_workspace(folder)
    assert [c.location for c in ws.chunks] == ["slide 1: Exam", "slide 2: Not cumulative"]
    reasons = {l: r for _, r, locs in group_not_used(ws.not_used) for l in locs}
    assert reasons["slide 3: Late"] == "under 2 words of text"
    assert reasons["slide 4: Questions?"].startswith("filler") and reasons["slide 5: Break"].startswith("filler")
    ws.close()


def test_filler_is_only_skipped_when_short(tmp_path):
    folder = short_deck(tmp_path, ("Agenda", ["Grading policy, late work and the final exam are covered today"]),
                        ("Thank you", ["Office hours Tuesday 3pm in room 204"]))
    ws = build_workspace(folder)
    assert len(ws.chunks) == 2        # long enough to carry content, so kept
    ws.close()


def test_a_short_slide_is_searchable_and_citable(tmp_path):
    from tools import search_notes
    folder = short_deck(tmp_path, ("Late work", ["10% per day"]))
    ws = build_workspace(folder)
    hits = search_notes("late work penalty per day", db_path=ws.db_path)
    assert hits and hits[0]["citation"] == "d.pptx > slide 1: Late work"
    ws.close()


def test_a_short_slide_joins_its_neighbours_for_the_guide_and_quiz(tmp_path):
    folder = short_deck(tmp_path, ("Late work", ["10% per day"]), ("Grading", ["Homework is graded within seven days of submission"]))
    ws = build_workspace(folder)
    assert len(ws.chunks) == 2 and [u.location for u in ws.units] == ["slides 1-2"]
    ws.close()


def test_markdown_sections_need_four_words(tmp_path):
    folder = tmp_path / "md"
    folder.mkdir()
    (folder / "n.md").write_text("# Title line\n\n## Grain\nOne row each.\n\n## Exam\nThe exam is not cumulative.\n")
    ws = build_workspace(folder)
    assert [c.location for c in ws.chunks] == ["Exam"]
    assert {r for _, r, _ in group_not_used(ws.not_used)} == {"under 4 words of text"}
    ws.close()
