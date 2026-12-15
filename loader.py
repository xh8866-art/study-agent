"""Read notes files into Sections: (source file, location, text).

The (source, location) pair is what later becomes a citation, e.g.
  week2_airflow_orchestration.md > Idempotency
"""
import re
import warnings
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from pypdf import PdfReader

from guard import strip_hidden

MIN_WORDS = 10  # drop tiny fragments such as a title line with no real content
SUPPORTED = {".md", ".txt", ".pdf", ".docx"}


@dataclass
class Section:
    source: str    # file name
    location: str  # heading text, or "page N" for PDFs
    text: str


def _keep(sections: list[Section]) -> list[Section]:
    return [s for s in sections if len(s.text.split()) >= MIN_WORDS]


def _clean(text: str, sanitize: bool) -> str:
    """With sanitize on, the model only ever sees what a human reader sees:
    no HTML comments, no zero-width characters (see guard.strip_hidden)."""
    return strip_hidden(text) if sanitize else text


def load_markdown(path: Path, sanitize: bool = True) -> list[Section]:
    sections, heading, lines = [], path.stem, []
    for line in _clean(path.read_text(encoding="utf-8"), sanitize).splitlines():
        m = re.match(r"^#{1,6}\s+(.*)", line)
        if m:  # a heading closes the previous section and opens a new one
            sections.append(Section(path.name, heading, "\n".join(lines).strip()))
            heading, lines = m.group(1).strip(), []
        else:
            lines.append(line)
    sections.append(Section(path.name, heading, "\n".join(lines).strip()))
    return _keep(sections)


def load_text(path: Path, sanitize: bool = True) -> list[Section]:
    text = _clean(path.read_text(encoding="utf-8"), sanitize)
    return _keep([Section(path.name, path.stem, text)])


def _paragraph_text(p, sanitize: bool) -> str:
    """Paragraph text; with sanitize on, runs formatted as hidden are left out."""
    if sanitize and any(r.font.hidden for r in p.runs):
        return _clean("".join(r.text for r in p.runs if not r.font.hidden), sanitize)
    return _clean(p.text, sanitize)


def load_docx(path: Path, sanitize: bool = True) -> list[Section]:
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
    return _keep(sections)


def load_pdf(path: Path, sanitize: bool = True) -> list[Section]:
    sections = []
    for i, page in enumerate(PdfReader(path).pages, start=1):
        # PDFs cannot be checked for hidden text (colour is not exposed), so only
        # zero-width characters are removed here; guard.scan() covers the rest.
        text = _clean((page.extract_text() or ""), sanitize).strip()
        if not text:
            # Typical of scanned PDFs: the page is an image, so there is no text.
            warnings.warn(
                f"{path.name} page {i} has no extractable text "
                "(scanned image?) and was skipped; OCR is not supported",
                stacklevel=2,
            )
        sections.append(Section(path.name, f"page {i}", text))
    return _keep(sections)


LOADERS = {".md": load_markdown, ".txt": load_text,
           ".pdf": load_pdf, ".docx": load_docx}


def load_folder(folder: str | Path, sanitize: bool = True) -> list[Section]:
    """Load every supported file in a folder (sorted, so output is stable)."""
    out = []
    for path in sorted(Path(folder).iterdir()):
        if path.suffix.lower() in SUPPORTED:
            out.extend(LOADERS[path.suffix.lower()](path, sanitize))
    return out


if __name__ == "__main__":
    import sys
    for s in load_folder(sys.argv[1] if len(sys.argv) > 1 else "sample_notes"):
        print(f"{s.source} > {s.location}  ({len(s.text.split())} words)")
