"""Numbered citation markers: display only, and they must never lose or invent a source."""
from display import badge_text, number_citations

A = "[week1_spark_basics.md > Caching]"
B = "[week2_airflow_orchestration.md > Idempotency]"


def test_each_distinct_source_gets_one_number_in_order_of_first_use():
    text, sources = number_citations(f"Cache after a filter. {A} Retries re-run tasks. {B} Cache again later. {A}")
    assert sources == ["week1_spark_basics.md > Caching", "week2_airflow_orchestration.md > Idempotency"]
    assert text == ("Cache after a filter. :gray-badge[1] Retries re-run tasks. :gray-badge[2] "
                    "Cache again later. :gray-badge[1]")


def test_text_without_citations_is_untouched():
    assert number_citations("Nothing cited here.") == ("Nothing cited here.", [])
    assert number_citations("") == ("", [])
    assert number_citations(None) == ("", [])


def test_square_brackets_that_are_not_citations_survive():
    text, sources = number_citations(f"Use arr[0] and [a note] here {A}")
    assert sources == ["week1_spark_basics.md > Caching"] and "arr[0]" in text and "[a note]" in text


def test_every_citation_in_the_original_is_accounted_for():
    original = f"One {A} two {B} three {A} four {B}"
    text, sources = number_citations(original)
    assert text.count(":gray-badge[") == original.count("[week")
    assert len(sources) == 2


def test_a_citation_in_a_bullet_keeps_the_bullet_intact():
    text, _ = number_citations(f"- A star schema has one fact table. {A}\n- Snowflake normalises dimensions. {B}")
    assert text.splitlines()[0].startswith("- A star schema") and text.splitlines()[1].startswith("- Snowflake")


def test_badge_text_escapes_what_markdown_would_read():
    assert badge_text("week2_airflow_orchestration.md") == "week2\\_airflow\\_orchestration.md"
    assert badge_text("a*b`c[d]") == "a\\*b\\`c\\[d\\]"


def test_a_full_stop_after_the_citation_moves_in_front_of_the_marker():
    text, _ = number_citations(f"A task is idempotent {A}. Retries re-run tasks {B}.")
    assert text == "A task is idempotent. :gray-badge[1] Retries re-run tasks. :gray-badge[2]"
