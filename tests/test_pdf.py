"""PDF loader tests. PDFs are built in memory, so no binary fixtures are committed."""
import warnings
from pathlib import Path

import pytest

from loader import load_folder, load_pdf


def make_pdf(page_texts: list[str]) -> bytes:
    """Build a minimal valid PDF with one line of text per page."""
    n = len(page_texts)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(n))
    objs = {
        1: "<< /Type /Catalog /Pages 2 0 R >>",
        2: f"<< /Type /Pages /Kids [{kids}] /Count {n} >>",
        3: "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    for i, text in enumerate(page_texts):
        page_id, content_id = 4 + 2 * i, 5 + 2 * i
        objs[page_id] = (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
        )
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
        objs[content_id] = f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream"

    out, offsets = b"%PDF-1.4\n", {}
    for num in sorted(objs):
        offsets[num] = len(out)
        out += f"{num} 0 obj\n{objs[num]}\nendobj\n".encode()
    xref_at = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for num in sorted(objs):
        out += f"{offsets[num]:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_at}\n%%EOF\n").encode()
    return out


PAGE1 = "Spark executors run tasks on partitions and keep cached data in memory for reuse"
PAGE2 = "Airflow schedules each DAG run and retries failed tasks after a configured delay"


def test_pdf_pages_become_sections_with_page_locations(tmp_path):
    path = tmp_path / "lecture.pdf"
    path.write_bytes(make_pdf([PAGE1, PAGE2]))
    sections = load_pdf(path)
    assert [s.location for s in sections] == ["page 1", "page 2"]
    assert all(s.source == "lecture.pdf" for s in sections)
    assert "executors" in sections[0].text
    assert "retries" in sections[1].text


def test_short_pdf_page_is_dropped(tmp_path):
    path = tmp_path / "mostly_blank.pdf"
    path.write_bytes(make_pdf([PAGE1, "Page 2"]))
    assert [s.location for s in load_pdf(path)] == ["page 1"]


def test_blank_pdf_page_warns_that_it_was_skipped(tmp_path):
    path = tmp_path / "scanned.pdf"
    path.write_bytes(make_pdf([PAGE1, ""]))  # page 2 has no text, like a scan
    with pytest.warns(UserWarning, match=r"scanned\.pdf page 2 has no extractable text"):
        sections = load_pdf(path)
    assert [s.location for s in sections] == ["page 1"]


def test_short_but_nonempty_page_does_not_warn(tmp_path):
    path = tmp_path / "slides.pdf"
    path.write_bytes(make_pdf([PAGE1, "Page 2"]))
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # any warning would fail the test
        load_pdf(path)


def test_sample_slide_deck_keeps_short_pages_that_have_a_few_words():
    sections = load_pdf(Path("sample_notes/week5_sql_performance_slides.pdf"))
    # page 1 (a 7-word title slide) and page 5 (a 7-word "Query flow" slide) clear the 4-word floor
    assert [s.location for s in sections] == [f"page {i}" for i in range(1, 7)]
    assert sections[1].text.startswith("Reading a query plan")  # no headings: title is text
    assert sections[4].text.startswith("Query flow")


def test_load_folder_picks_up_pdf_and_skips_other_files(tmp_path):
    (tmp_path / "a.pdf").write_bytes(make_pdf([PAGE1]))
    (tmp_path / "image.png").write_bytes(b"not a note")
    sections = load_folder(tmp_path)
    assert {s.source for s in sections} == {"a.pdf"}
