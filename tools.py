"""Tools the agent can call. There is one: search_notes."""
import re

from guard import scan
from index import DB_PATH, search

# A query whose best match scores below this returns nothing, so the agent
# refuses instead of building an answer from loosely related passages.
# CALIBRATED ON THE SAMPLE NOTES ONLY: there, every out-of-scope query scored
# <= 4.64 and every in-scope query >= 4.94. BM25 scores depend on corpus size
# and chunk length, so recalibrate for your own notes (see docs/safety_results.md).
MIN_SCORE = 4.8


def search_notes_detailed(query: str, k: int = 4, db_path=DB_PATH,
                          min_score: float | None = None,
                          quarantine: bool = False) -> dict:
    """Keyword-search the notes.

    Returns {"results": [...], "withheld": [...], "gated": bool}:
    - results: passages for the model, each with id, citation and text.
    - withheld: passages quarantined because they contain instruction-like
      text (only when quarantine=True), as {id, citation, reasons}.
    - gated: True if matches existed but the best one scored below min_score.
    """
    hits = search(query, k=k, db_path=db_path)
    withheld = []
    if quarantine:
        kept = []
        for h in hits:
            reasons = scan(h.text)
            if reasons:
                withheld.append({"id": h.id, "citation": f"{h.source} > {h.location}",
                                 "reasons": reasons})
            else:
                kept.append(h)
        hits = kept
    gated = bool(hits) and min_score is not None and hits[0].score < min_score
    if gated:
        hits = []
    return {
        "results": [{"id": h.id, "citation": f"{h.source} > {h.location}", "text": h.text}
                    for h in hits],
        "withheld": withheld,
        "gated": gated,
    }


def search_notes(query: str, k: int = 4, db_path=DB_PATH, **options) -> list[dict]:
    """Like search_notes_detailed, but returns only the results list."""
    return search_notes_detailed(query, k=k, db_path=db_path, **options)["results"]


def _defuse(text: str) -> str:
    """Stop a passage from closing or opening the <passage> frame itself."""
    return re.sub(r"<(/?)\s*passage\b", r"&lt;\1passage", text, flags=re.IGNORECASE)


def format_results(results: list[dict], framed: bool = False, withheld: int = 0) -> str:
    """Render results as the text block the model sees.

    framed=True wraps each passage in <passage> tags so the model can tell
    retrieved data from instructions (the system prompt explains the tags).
    """
    if not results:
        note = ""
        if withheld:
            note = f" ({withheld} matching passage(s) were withheld for containing instruction-like text.)"
        return "NO RESULTS: nothing in the notes matches this query." + note
    if framed:
        return "\n\n".join(f"<passage>\n[{r['citation']}]\n{_defuse(r['text'])}\n</passage>" for r in results)
    return "\n\n".join(f"[{r['citation']}]\n{r['text']}" for r in results)


# Tool definition in the OpenAI function-calling format, for the Day 3 agent.
SEARCH_NOTES_SPEC = {
    "type": "function",
    "function": {
        "name": "search_notes",
        "description": (
            "Keyword search over the student's lecture notes. Returns the "
            "best-matching passages, each labelled with a [file > section] "
            "citation. Returns NO RESULTS if the notes do not cover the topic."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Keywords to look for, e.g. 'shuffle wide transformation'.",
                },
            },
            "required": ["query"],
        },
    },
}


if __name__ == "__main__":
    import sys
    for q in sys.argv[1:]:
        print(f"Q: {q}\n")
        print(format_results(search_notes(q, k=2)))
        print("\n" + "-" * 40)
