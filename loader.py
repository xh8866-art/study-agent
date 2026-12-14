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

MIN_WORDS = 10  # drop tiny fragments such as a title line with no real content
SUPPORTED = {".md", ".txt", ".pdf", ".docx"}


@dataclass
class Section:
    source: str    # file name
    location: str  # heading text, or "page N" for PDFs
    text: str


def _keep(sections: list[Section]) -> list[Section]:
    return [s for s in sections if len(s.text.split()) >= MIN_WORDS]


def load_markdown(path: Path) -> list[Section]:
    sections, heading, lines = [], path.stem, []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^#{1,6}\s+(.*)", line)
        if m:  # a heading closes the previous section and opens a new one
            sections.append(Section(path.name, heading, "\n".join(lines).strip()))
            heading, lines = m.group(1).strip(), []
        else:
            lines.append(line)
    sections.append(Section(path.name, heading, "\n".join(lines).strip()))
    return _keep(sections)


def load_text(path: Path) -> list[Section]:
    return _keep([Section(path.name, path.stem, path.read_text(encoding="utf-8"))])


def load_docx(path: Path) -> list[Section]:
    sections, heading, lines = [], path.stem, []
    for p in Document(path).paragraphs:
        style = p.style.name or ""
        if style.startswith("Heading") or style == "Title":
            sections.append(Section(path.name, heading, "\n".join(lines).strip()))
            heading, lines = p.text.strip(), []
        elif p.text.strip():
            bullet = "- " if "List" in style else ""
            lines.append(bullet + p.text.strip())
    sections.append(Section(path.name, heading, "\n".join(lines).strip()))
    return _keep(sections)


def load_pdf(path: Path) -> list[Section]:
    sections = []
    for i, page in enumerate(PdfReader(path).pages, start=1):
        text = (page.extract_text() or "").strip()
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


def load_folder(folder: str | Path) -> list[Section]:
    """Load every supported file in a folder (sorted, so output is stable)."""
    out = []
    for path in sorted(Path(folder).iterdir()):
        if path.suffix.lower() in SUPPORTED:
            out.extend(LOADERS[path.suffix.lower()](path))
    return out


if __name__ == "__main__":
    import sys
    for s in load_folder(sys.argv[1] if len(sys.argv) > 1 else "sample_notes"):
        print(f"{s.source} > {s.location}  ({len(s.text.split())} words)")
