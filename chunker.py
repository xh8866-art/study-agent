"""Turn Sections into Chunks: small, citable pieces with stable IDs.

A section is split only if it is longer than MAX_WORDS. `text` is always the
exact original wording, so a quote can be checked against it verbatim.
"""
import re
from dataclasses import dataclass

from loader import Section

MAX_WORDS = 200
OVERLAP_SENTENCES = 1


@dataclass
class Chunk:
    id: str        # e.g. week2_airflow_orchestration.md#idempotency-0
    source: str
    location: str
    text: str


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _pieces(text: str) -> list[str]:
    """Split on line breaks and sentence ends, keeping wording intact."""
    out = []
    for line in text.splitlines():
        out.extend(p for p in re.split(r"(?<=[.!?])\s+", line.strip()) if p)
    return out


def split_text(text: str, max_words: int = MAX_WORDS,
               overlap: int = OVERLAP_SENTENCES) -> list[str]:
    if len(text.split()) <= max_words:
        return [text]
    chunks, current = [], []
    for piece in _pieces(text):
        words = sum(len(p.split()) for p in current)
        if current and words + len(piece.split()) > max_words:
            chunks.append("\n".join(current))
            current = current[-overlap:] if overlap else []
        current.append(piece)
    chunks.append("\n".join(current))
    return chunks


def chunk_sections(sections: list[Section]) -> list[Chunk]:
    chunks, seen = [], {}
    for sec in sections:
        base = f"{sec.source}#{_slug(sec.location)}"
        for text in split_text(sec.text):
            n = seen.get(base, 0)  # counter keeps IDs unique and stable
            seen[base] = n + 1
            chunks.append(Chunk(f"{base}-{n}", sec.source, sec.location, text))
    return chunks


if __name__ == "__main__":
    from loader import load_folder
    cs = chunk_sections(load_folder("sample_notes"))
    print(f"{len(cs)} chunks")
    for c in cs[:5]:
        print(c.id, f"({len(c.text.split())} words)")
