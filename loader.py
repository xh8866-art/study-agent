"""Read notes files into Sections: (source file, location, text).

The (source, location) pair is what later becomes a citation, e.g.
  week2_airflow_orchestration.md > Idempotency

Anything that is not used (an image-only slide, a hidden slide, a fragment
under MIN_WORDS, an unreadable file) can be recorded: pass a list as `skipped`
and each loader appends a Skipped(source, location, reason) to it.
"""
import re
import warnings
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pypdf import PdfReader

from guard import strip_hidden

MIN_WORDS = 4         # Markdown, text, Word: drop fragments such as a heading with one stray word under it
MIN_WORDS_SLIDE = 2   # slides and PDF pages: a short slide can be a real fact ("Not cumulative"), so the floor is lower
# Titles of slides that carry no content. Only skipped when the slide is short (see _is_filler).
FILLER_TITLES = {"thank you", "thanks", "thank you questions", "questions", "any questions", "questions and answers",
                 "qa", "q and a", "agenda", "the end", "end", "break", "contact", "contact me"}
FILLER_MAX_WORDS = 6
SUPPORTED = {".md", ".txt", ".pdf", ".docx", ".pptx"}


@dataclass
class Section:
    source: str    # file name
    location: str  # heading text, or "page N" for PDFs
    text: str


@dataclass
class Skipped:
    source: str
    location: str  # "slide 4", "page 7", a heading, or "(file)" for a whole file
    reason: str


def _is_filler(text: str) -> bool:
    """A short slide whose title is "Thank you", "Questions?", "Agenda" and the like."""
    if len(text.split()) > FILLER_MAX_WORDS:
        return False
    title = re.sub(r"[^a-z0-9 ]+", " ", text.strip().split("\n", 1)[0].lower().replace("&", " and "))
    title = " ".join(title.split())
    whole = " ".join(re.sub(r"[^a-z0-9 ]+", " ", text.lower().replace("&", " and ")).split())
    return title in FILLER_TITLES or whole in FILLER_TITLES or bool(re.fullmatch(r"(page|slide)? ?\d+( ?(of|/) ?\d+)?", whole))


def _keep(sections: list[Section], skipped: list[Skipped] | None = None,
          min_words: int = MIN_WORDS, filler: bool = False) -> list[Section]:
    kept = []
    for s in sections:
        words = len(s.text.split())
        if filler and words and _is_filler(s.text):
            if skipped is not None:
                skipped.append(Skipped(s.source, s.location, "filler slide (thank you, questions, agenda)"))
        elif words >= min_words:
            kept.append(s)
        elif skipped is not None and words:   # empty ones are reported by the loader that knows why
            skipped.append(Skipped(s.source, s.location, f"under {min_words} words of text"))
    return kept


def _clean(text: str, sanitize: bool) -> str:
    """With sanitize on, the model only ever sees what a human reader sees:
    no HTML comments, no zero-width characters (see guard.strip_hidden)."""
    return strip_hidden(text) if sanitize else text


def load_markdown(path: Path, sanitize: bool = True, skipped: list[Skipped] | None = None) -> list[Section]:
    sections, heading, lines = [], path.stem, []
    for line in _clean(path.read_text(encoding="utf-8"), sanitize).splitlines():
        m = re.match(r"^#{1,6}\s+(.*)", line)
        if m:  # a heading closes the previous section and opens a new one
            sections.append(Section(path.name, heading, "\n".join(lines).strip()))
            heading, lines = m.group(1).strip(), []
        else:
            lines.append(line)
    sections.append(Section(path.name, heading, "\n".join(lines).strip()))
    return _keep(sections, skipped)


def load_text(path: Path, sanitize: bool = True, skipped: list[Skipped] | None = None) -> list[Section]:
    text = _clean(path.read_text(encoding="utf-8"), sanitize)
    return _keep([Section(path.name, path.stem, text)], skipped)


def _paragraph_text(p, sanitize: bool) -> str:
    """Paragraph text; with sanitize on, runs formatted as hidden are left out."""
    if sanitize and any(r.font.hidden for r in p.runs):
        return _clean("".join(r.text for r in p.runs if not r.font.hidden), sanitize)
    return _clean(p.text, sanitize)


def load_docx(path: Path, sanitize: bool = True, skipped: list[Skipped] | None = None) -> list[Section]:
    sections, heading, lines = [], path.stem, []
    for p in Document(path).paragraphs:
        style = p.style.name or ""
        text = _paragraph_text(p, sanitize).strip()
        if style.startswith("Heading") or style == "Title":
            sections.append(Section(path.name, heading, "\n".join(lines).strip()))
            heading, lines = text, []
        elif text:
            bullet = "- " if "List" in style else ""
            lines.append(bullet + text)
    sections.append(Section(path.name, heading, "\n".join(lines).strip()))
    return _keep(sections, skipped)


# PDF text extraction can glue a label onto the next word ("Wk 2-3OLTP databases"), which
# turns the term into one unsearchable token ("3oltp"). A lone number stuck to a capitalised
# word gets a space; sizes such as "10GB" are left alone.
_GLUED = re.compile(
    r"(?<![A-Za-z0-9.])(\d{1,2})(?=(?!(?:[KMGTP]i?B|[KMGT]?[Bb]ps|[KMG]Hz)\b)(?:[A-Z]{2,}|[A-Z][a-z]))"
)


def _unglue(text: str) -> str:
    return _GLUED.sub(r"\1 ", text)


def load_pdf(path: Path, sanitize: bool = True, skipped: list[Skipped] | None = None) -> list[Section]:
    sections = []
    for i, page in enumerate(PdfReader(path).pages, start=1):
        # PDFs cannot be checked for hidden text (colour is not exposed), so only
        # zero-width characters are removed here; guard.scan() covers the rest.
        text = _unglue(_clean((page.extract_text() or ""), sanitize)).strip()
        if not text:
            # Typical of scanned PDFs and image-only slides: no text to read.
            if skipped is not None:
                skipped.append(Skipped(path.name, f"page {i}", "no text, probably an image (OCR is not supported)"))
            else:
                warnings.warn(
                    f"{path.name} page {i} has no extractable text "
                    "(scanned image?) and was skipped; OCR is not supported",
                    stacklevel=2,
                )
        sections.append(Section(path.name, f"page {i}", text))
    return _keep(sections, skipped, MIN_WORDS_SLIDE, filler=True)


# --- PowerPoint -----------------------------------------------------------------------------

def _frame_lines(frame) -> list[str]:
    return [p.text.strip() for p in frame.paragraphs if p.text.strip()]


def _shape_lines(shape) -> list[str]:
    """Text of a shape: text frames, table cells, and anything inside groups."""
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        return [line for child in shape.shapes for line in _shape_lines(child)]
    if getattr(shape, "has_table", False) and shape.has_table:
        rows = (" | ".join(c.text.strip() for c in row.cells if c.text.strip()) for row in shape.table.rows)
        return [r for r in rows if r]
    if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        return _frame_lines(shape.text_frame)
    return []


def _slide_title(slide) -> str:
    title = slide.shapes.title.text.strip() if slide.shapes.title is not None else ""
    title = re.sub(r"[\[\]>\n\r]+", " ", title)   # these would break the "file > location" citation format
    return " ".join(title.split())[:60]


def load_pptx(path: Path, sanitize: bool = True, skipped: list[Skipped] | None = None) -> list[Section]:
    """One Section per slide: title, body text, table cells and speaker notes.

    Hidden slides are left out when sanitising (the author chose not to show
    them). Pictures are not read, so an image-only slide is skipped.
    """
    sections = []

    def skip(location: str, reason: str) -> None:
        if skipped is not None:
            skipped.append(Skipped(path.name, location, reason))

    for i, slide in enumerate(Presentation(path).slides, start=1):
        if sanitize and slide._element.get("show") == "0":
            skip(f"slide {i}", "hidden slide")
            continue
        title_shape = slide.shapes.title
        lines = [] if title_shape is None else _frame_lines(title_shape.text_frame)
        for shape in slide.shapes:
            if title_shape is not None and shape.shape_id == title_shape.shape_id:
                continue
            lines.extend(_shape_lines(shape))
        notes = _frame_lines(slide.notes_slide.notes_text_frame) if slide.has_notes_slide else []
        if notes:
            lines.append("Speaker notes: " + " ".join(notes))
        text = _clean("\n".join(lines), sanitize).strip()
        title = _slide_title(slide)
        location = f"slide {i}: {title}" if title else f"slide {i}"
        if not text:
            skip(f"slide {i}", "no text, probably an image (OCR is not supported)")
        sections.append(Section(path.name, location, text))
    return _keep(sections, skipped, MIN_WORDS_SLIDE, filler=True)


LOADERS = {".md": load_markdown, ".txt": load_text,
           ".pdf": load_pdf, ".docx": load_docx, ".pptx": load_pptx}


def load_folder(folder: str | Path, sanitize: bool = True,
                skipped: list[Skipped] | None = None) -> list[Section]:
    """Load every supported file in a folder (sorted, so output is stable).

    With `skipped` given, an unreadable file is recorded there and the rest
    still load. Without it, the error is raised.
    """
    out = []
    for path in sorted(Path(folder).iterdir()):
        suffix = path.suffix.lower()
        if suffix not in SUPPORTED:
            continue
        try:
            out.extend(LOADERS[suffix](path, sanitize, skipped))
        except Exception as err:  # noqa: BLE001 - any parser error means "unreadable"
            if skipped is None:
                raise
            skipped.append(Skipped(path.name, "(file)", f"could not be read ({type(err).__name__})"))
    return out


if __name__ == "__main__":
    import sys
    for s in load_folder(sys.argv[1] if len(sys.argv) > 1 else "sample_notes"):
        print(f"{s.source} > {s.location}  ({len(s.text.split())} words)")
