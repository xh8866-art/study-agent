"""Turn Sections into Chunks: small, citable pieces with stable IDs.

A section is split only if it is longer than MAX_WORDS. `text` is always the
exact original wording, so a quote can be checked against it verbatim.
"""
import re
from dataclasses import dataclass

from loader import Section

MAX_WORDS = 200
OVERLAP_SENTENCES = 1
UNIT_WORDS = 220   # a study unit is about this long: several slides or pages together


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


_SLIDE_OR_PAGE = re.compile(r"^(slide|page) (\d+)")


def group_units(chunks: list[Chunk], target_words: int = UNIT_WORDS) -> list[Chunk]:
    """Study units for the guide and quiz: consecutive slides or PDF pages joined into groups.

    One slide is a few bullets, too little to ask a fair question about or to
    rank as "core" on its own, and a 150-slide deck would give 150 "must know"
    points. So consecutive slides/pages of the same file are merged until a group
    reaches `target_words`, labelled like "slides 7-12". Search keeps the single
    slides (a citation should name one slide); only generation uses the groups.
    Sections from Markdown, text and Word files are already section-sized and
    pass through unchanged, as does a slide that is longer than the target.
    """
    units, run = [], []

    def flush():
        if len(run) == 1:
            units.append(run[0])
        elif run:
            first, last = run[0], run[-1]
            kind = _SLIDE_OR_PAGE.match(first.location).group(1)
            a, b = _SLIDE_OR_PAGE.match(first.location).group(2), _SLIDE_OR_PAGE.match(last.location).group(2)
            label = f"{kind}s {a}-{b}"
            units.append(Chunk(f"{first.source}#{_slug(label)}", first.source, label,
                               "\n\n".join(r.text for r in run)))
        run.clear()

    for ch in chunks:
        if not _SLIDE_OR_PAGE.match(ch.location):
            flush()
            units.append(ch)
            continue
        words = sum(len(r.text.split()) for r in run)
        if run and (run[0].source != ch.source or words + len(ch.text.split()) > target_words):
            flush()
        run.append(ch)
    flush()
    return units


if __name__ == "__main__":
    from loader import load_folder
    cs = chunk_sections(load_folder("sample_notes"))
    print(f"{len(cs)} chunks")
    for c in cs[:5]:
        print(c.id, f"({len(c.text.split())} words)")
