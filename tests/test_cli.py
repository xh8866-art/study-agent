"""Command-line tools with --notes / --out. A scripted fake model stands in for the API."""
from pathlib import Path

import pytest

import agent
import llm
import quiz
import study_guide
import workspace
from tests.fakes import FakeModel, call, say
from tests.test_app import content_fake

NOTE = """# Caching

Calling cache on a DataFrame keeps it in memory instead of recomputing it each time an action runs,
which helps when the same data is reused across several steps of a job.

# Partitions

Data is divided into partitions for processing, and one task processes exactly one partition at a time,
so more partitions means more tasks that can run in parallel across the cluster.
"""


@pytest.fixture
def notes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)        # nothing a tool writes can land in the repo
    (tmp_path / "docs").mkdir()
    folder = tmp_path / "mynotes"
    folder.mkdir()
    (folder / "spark.md").write_text(NOTE)
    return folder


def written_docs(tmp_path):
    return sorted(p.name for p in (tmp_path / "docs").iterdir())


# --- parse_cli --------------------------------------------------------------------------

def test_defaults_are_the_sample_notes():
    cli = workspace.parse_cli(["What", "is", "this"])
    assert cli.is_sample and cli.out is None and cli.rest == ["What", "is", "this"]


def test_notes_and_out_are_pulled_out_wherever_they_appear(notes):
    cli = workspace.parse_cli(["--out", "x.md", "topic", "--notes", str(notes), "--skip-judge"])
    assert cli.notes == str(notes) and cli.out == "x.md" and cli.rest == ["topic", "--skip-judge"]
    assert not cli.is_sample


@pytest.mark.parametrize("argv, message", [
    (["--notes"], "--notes needs a value"),
    (["--notes", "--out", "x"], "--notes needs a value"),
    (["--out"], "--out needs a file name"),
    (["--notes", "no_such_folder"], "Notes folder not found: no_such_folder"),
])
def test_bad_options_exit_with_a_plain_message(argv, message, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as err:
        workspace.parse_cli(argv)
    assert message in str(err.value)


def test_private_notes_are_never_written_to_the_sample_files(notes):
    cli = workspace.parse_cli(["--notes", str(notes)])
    assert workspace.output_target(cli, "docs/sample_quiz.md") is None
    cli = workspace.parse_cli(["--notes", str(notes), "--out", "mine.md"])
    assert workspace.output_target(cli, "docs/sample_quiz.md") == "mine.md"


def test_the_sample_notes_still_write_the_sample_files():
    cli = workspace.parse_cli([])
    assert workspace.output_target(cli, "docs/sample_quiz.md") == "docs/sample_quiz.md"


# --- the three tools on a custom folder ---------------------------------------------------

def test_agent_answers_from_a_custom_folder(notes, monkeypatch, capsys, tmp_path):
    fake = FakeModel([call("cache dataframe"), say("Cache keeps it in memory [spark.md > Caching].")])
    monkeypatch.setattr(agent.llm, "chat", fake.chat)
    monkeypatch.setattr(agent.runlog, "LOG_PATH", None)
    agent.main(["--notes", str(notes), "What does cache do?"])
    out = capsys.readouterr().out
    assert "status: answered" in out and "[spark.md > Caching]" in out
    assert "REFUSED" not in out   # the sample-tuned gate is off for your own notes


def test_agent_with_an_empty_folder_says_so(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "empty").mkdir()
    with pytest.raises(SystemExit, match="No readable notes"):
        agent.main(["--notes", "empty", "anything"])


def test_quiz_prints_instead_of_writing_for_custom_notes(notes, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(llm, "chat", content_fake)
    quiz.main(["1", "--notes", str(notes)])
    out = capsys.readouterr().out
    assert "questions passed validation" in out and "## Answers" in out
    assert written_docs(tmp_path) == []


def test_quiz_writes_where_asked(notes, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(llm, "chat", content_fake)
    quiz.main(["1", "--notes", str(notes), "--out", "q.md"])
    assert "wrote q.md" in capsys.readouterr().out
    assert "## Answers" in Path("q.md").read_text() and written_docs(tmp_path) == []


def test_study_guide_on_custom_notes_touches_no_tracked_files(notes, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(llm, "chat", content_fake)
    study_guide.main(["--notes", str(notes)])
    out = capsys.readouterr().out
    assert "## Must know" in out and "wrote" not in out
    assert written_docs(tmp_path) == []          # no sample guide, no guide_results.md


def test_study_guide_topic_on_custom_notes(notes, monkeypatch, capsys):
    monkeypatch.setattr(llm, "chat", content_fake)
    study_guide.main(["kubernetes autoscaling", "--notes", str(notes)])
    assert "No section of your notes matches" in capsys.readouterr().out


# --- slide decks in the terminal ---------------------------------------------------------

def test_cli_reports_unused_slides_and_skips_an_unreadable_file(tmp_path, monkeypatch, capsys):
    from tests.decks import add_image_slide, deck
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "decks"
    folder.mkdir()
    deck(folder / "lecture.pptx", n_text=6, extra=lambda prs: add_image_slide(prs))
    (folder / "broken.pptx").write_bytes(b"not a presentation")
    monkeypatch.setattr(llm, "chat", content_fake)
    quiz.main(["1", "--notes", str(folder)])
    out = capsys.readouterr().out
    assert "not used: lecture.pptx: 1 not used (no text, probably an image" in out
    assert "not used: broken.pptx: not used (could not be read" in out
    assert "questions passed validation" in out


def test_cli_groups_slides_into_units(tmp_path, monkeypatch, capsys):
    from tests.decks import deck
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "decks"
    folder.mkdir()
    deck(folder / "lecture.pptx", n_text=12)
    monkeypatch.setattr(llm, "chat", content_fake)
    study_guide.main(["--notes", str(folder)])
    out = capsys.readouterr().out
    assert "slides 1-" in out and "slide 1:" not in out
