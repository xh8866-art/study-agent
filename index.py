"""SQLite FTS5 keyword index over chunks. No embeddings, no extra services."""
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from chunker import Chunk

DB_PATH = Path(".cache/index.db")

# Words too common to help ranking. Kept small and obvious on purpose.
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for",
    "from", "how", "in", "is", "it", "of", "on", "or", "the", "to", "was",
    "what", "when", "where", "which", "who", "why", "with",
}


@dataclass
class Hit:
    id: str
    source: str
    location: str
    text: str
    score: float  # higher = better match


def build_index(chunks: list[Chunk], db_path: Path = DB_PATH) -> None:
    """Rebuild the index from scratch. It is disposable; notes are the truth."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path)
    con.execute("DROP TABLE IF EXISTS chunks")
    # porter stemming: "transformations" also matches "transformation"
    con.execute(
        "CREATE VIRTUAL TABLE chunks USING fts5("
        "id UNINDEXED, source UNINDEXED, location, text, "
        "tokenize='porter unicode61')"
    )
    con.executemany(
        "INSERT INTO chunks VALUES (?, ?, ?, ?)",
        [(c.id, c.source, c.location, c.text) for c in chunks],
    )
    con.commit()
    con.close()


def _to_match(query: str) -> str:
    """Turn free text into a safe FTS5 query: quoted words joined by OR.

    Raw user text can contain characters (quotes, colons, hyphens) that
    FTS5 treats as syntax and rejects, so every word is quoted.
    """
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower())
             if w not in STOPWORDS]
    return " OR ".join(f'"{w}"' for w in words)


def search(query: str, k: int = 5, db_path: Path = DB_PATH) -> list[Hit]:
    match = _to_match(query)
    if not match:
        return []
    con = sqlite3.connect(db_path)
    # bm25 weights follow column order: id, source, location, text.
    # A heading match counts 5x a body match.
    rows = con.execute(
        "SELECT id, source, location, text, bm25(chunks, 0, 0, 5.0, 1.0) AS s "
        "FROM chunks WHERE chunks MATCH ? ORDER BY s LIMIT ?",
        (match, k),
    ).fetchall()
    con.close()
    # bm25 returns lower-is-better negatives; flip so bigger is better.
    return [Hit(r[0], r[1], r[2], r[3], -r[4]) for r in rows]


if __name__ == "__main__":
    import sys
    from chunker import chunk_sections
    from loader import load_folder

    chunks = chunk_sections(load_folder("sample_notes"))
    build_index(chunks)
    print(f"indexed {len(chunks)} chunks")
    for q in sys.argv[1:]:
        print(f"\nQ: {q}")
        for h in search(q, k=3):
            print(f"  {h.score:5.2f}  {h.id}")
