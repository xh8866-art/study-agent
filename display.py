"""Display-only text helpers for the app. No Streamlit calls here, so they can be tested directly."""
import re

from verify import CITATION


def badge_text(text: str) -> str:
    """Escape the characters markdown would otherwise read inside a badge."""
    return re.sub(r"([\\_*`\[\]])", r"\\\1", text)


def number_citations(text: str) -> tuple[str, list[str]]:
    """Display only: swap each `[file > section]` for a small number and list every source once.

    Returns (text with numbered markers, sources in order of first use). The verification already
    ran on the original text; this changes how it looks, not what was checked.
    """
    sources: list[str] = []

    def marker(m):
        cite, punct = m.group(1), m.group(2)
        if cite not in sources:
            sources.append(cite)
        return f"{punct} :gray-badge[{sources.index(cite) + 1}]"    # the full stop stays with its sentence

    return re.sub(r"\s*" + CITATION.pattern + r"([.,;:!?]?)", marker, text or ""), sources
