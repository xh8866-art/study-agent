"""Tools the agent can call. Day 2 has one: search_notes."""
from index import DB_PATH, search


def search_notes(query: str, k: int = 4, db_path=DB_PATH) -> list[dict]:
    """Keyword-search the notes. Returns [] when nothing matches.

    Each result carries the chunk id and a human-readable citation so any
    claim built from it can be traced back to a file and section.
    """
    return [
        {
            "id": h.id,
            "citation": f"{h.source} > {h.location}",
            "text": h.text,
        }
        for h in search(query, k=k, db_path=db_path)
    ]


def format_results(results: list[dict]) -> str:
    """Render results as the text block the model sees."""
    if not results:
        return "NO RESULTS: nothing in the notes matches this query."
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
