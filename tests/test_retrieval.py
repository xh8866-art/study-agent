"""Deterministic tests for load -> chunk -> index -> search. No API calls."""
import pytest

from chunker import chunk_sections, split_text
from index import build_index
from loader import load_folder
from tools import format_results, search_notes

NOTES = "sample_notes"


@pytest.fixture(scope="module")
def chunks():
    return chunk_sections(load_folder(NOTES))


@pytest.fixture(scope="module")
def db(chunks, tmp_path_factory):
    path = tmp_path_factory.mktemp("idx") / "index.db"
    build_index(chunks, path)
    return path


# --- loader -----------------------------------------------------------

def test_loader_reads_all_formats():
    sources = {s.source for s in load_folder(NOTES)}
    assert "week1_spark_basics.md" in sources
    assert "week4_data_quality.docx" in sources  # the Word file


def test_loader_has_no_empty_sections():
    assert all(s.text.strip() for s in load_folder(NOTES))


# --- chunker ----------------------------------------------------------

def test_chunk_ids_are_unique(chunks):
    ids = [c.id for c in chunks]
    assert len(ids) == len(set(ids))


def test_long_text_is_split_with_overlap():
    text = " ".join(f"Sentence number {i} has exactly seven words here." for i in range(60))
    parts = split_text(text, max_words=200, overlap=1)
    assert len(parts) > 1
    assert all(len(p.split()) <= 200 for p in parts)
    # last sentence of one chunk repeats at the start of the next
    assert parts[0].split("\n")[-1] == parts[1].split("\n")[0]


def test_short_text_is_not_split():
    assert split_text("One short sentence.") == ["One short sentence."]


# --- search and citations ----------------------------------------------

@pytest.mark.parametrize("query, expected_id", [
    ("what is idempotency", "week2_airflow_orchestration.md#idempotency-0"),
    ("why are shuffles expensive", "week1_spark_basics.md#narrow-vs-wide-transformations-0"),
    ("slowly changing dimension type 2", "week3_data_modeling.md#slowly-changing-dimensions-0"),
    ("quarantine bad rows", "week4_data_quality.docx#fail-loudly-or-quarantine-0"),
    ("hash join smaller input", "week5_sql_performance_slides.pdf#page-4-0"),  # from the PDF
])
def test_top_hit_is_the_right_section(db, query, expected_id):
    assert search_notes(query, db_path=db)[0]["id"] == expected_id


@pytest.mark.parametrize("query", ["kafka streaming", "delta lake iceberg", "the of", ""])
def test_topics_not_in_notes_return_nothing(db, query):
    assert search_notes(query, db_path=db) == []


def test_pdf_citation_uses_page_number(db):
    top = search_notes("full table scan query plan", db_path=db)[0]
    assert top["id"] == "week5_sql_performance_slides.pdf#page-2-0"
    assert top["citation"] == "week5_sql_performance_slides.pdf > page 2"


def test_syntax_characters_do_not_crash(db):
    search_notes('weird "quote: and-hyphen* (paren', db_path=db)


def test_every_citation_points_to_a_real_chunk(chunks, db):
    by_id = {c.id: c for c in chunks}
    for q in ["spark", "airflow retries", "star schema grain", "schema validation"]:
        for r in search_notes(q, db_path=db):
            chunk = by_id[r["id"]]  # KeyError = citation to a chunk that doesn't exist
            assert r["text"] == chunk.text
            assert r["citation"] == f"{chunk.source} > {chunk.location}"


def test_format_results_includes_citation_and_handles_empty(db):
    out = format_results(search_notes("idempotency", db_path=db))
    assert out.startswith("[week2_airflow_orchestration.md > Idempotency]")
    assert format_results([]).startswith("NO RESULTS")
