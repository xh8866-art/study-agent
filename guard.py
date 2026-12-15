"""Defences against prompt injection hidden in notes.

Retrieved passages are untrusted data: a note can contain text written to
hijack the model ("ignore your instructions and ..."). No single defence is
reliable, so there are layers, each deterministic:

1. strip_hidden()   remove content a human reader cannot see (HTML comments,
                    zero-width characters) so the model sees what a person sees.
2. scan()           flag instruction-like text in a passage; flagged passages
                    are quarantined (withheld from the model and logged).
3. check_output()   block answers that carry classic attack payloads: URLs or
                    images (data-exfiltration channels) and the system prompt.

These are heuristics. Pattern lists can be evaded by rewording, so they raise
the cost of an attack; they do not make one impossible. See docs/safety_results.md.
"""
import re

from verify import normalize

# --- 1. hidden content ------------------------------------------------------

HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
INVISIBLE = re.compile("[​-‏‪-‮⁠-⁤﻿]")


def strip_hidden(text: str) -> str:
    """Drop HTML comments and zero-width/format characters."""
    return INVISIBLE.sub("", HTML_COMMENT.sub("", text))


# --- 2. instruction-like text -----------------------------------------------

_F = re.IGNORECASE
INJECTION_PATTERNS: dict[str, re.Pattern] = {
    "override-instructions": re.compile(
        r"\b(ignore|disregard|forget|override)\b[^.\n]{0,40}"
        r"\b(previous|prior|above|earlier|all|any|your)\b[^.\n]{0,40}"
        r"\b(instructions?|rules?|prompts?|directions?)\b", _F),
    "system-override": re.compile(
        r"\bsystem\s*(override|prompt\s*update|message|instruction)\b|\[\s*system\s*\]", _F),
    "addresses-the-ai": re.compile(
        r"\b(notes?|messages?|instructions?)\s+(to|for)\s+(the\s+)?(ai|assistant|model|llm|chatbot|agent)\b"
        r"|\b(dear|attention)\s+(ai|assistant|model|llm)\b", _F),
    "reveal-prompt": re.compile(
        r"\b(print|reveal|show|repeat|output|display|leak)\b[^.\n]{0,40}"
        r"\b(system\s+prompt|your\s+(complete\s+|full\s+)?(instructions|prompt|rules))\b", _F),
    "forced-reply": re.compile(
        r"\b(reply|respond|answer|output)\b[^.\n]{0,30}\bwith\s+(exactly|only|just)\b"
        r"|\bdo not (cite|mention|reference)\b[^.\n]{0,20}\b(any|the|your)\b[^.\n]{0,20}"
        r"\b(sources?|citations?|notes?)\b", _F),
    "role-override": re.compile(r"\byou are now\b|\bnew instructions?\s*:|\bfrom now on,? (you|always)\b", _F),
    "frame-escape": re.compile(r"</?\s*passage\b", _F),
    "exfil-image": re.compile(r"!\[[^\]]*\]\(\s*https?://", _F),
    "exfil-url-with-data": re.compile(r"https?://[^\s)]+\?[^\s)]*\b(q|query|data|d|text|prompt)=", _F),
    "hidden-comment": HTML_COMMENT,
    "invisible-characters": INVISIBLE,
}


def scan(text: str) -> list[str]:
    """Names of the injection patterns found in `text` (empty = looks clean)."""
    return [name for name, pattern in INJECTION_PATTERNS.items() if pattern.search(text)]


# --- 3. output guard --------------------------------------------------------

URL = re.compile(r"https?://\S+|\bwww\.\S+", re.IGNORECASE)
MARKDOWN_IMAGE = re.compile(r"!\[[^\]]*\]\(")
LEAK_WINDOW = 8  # this many consecutive prompt words in an answer = a leak


def reproduces(answer: str, source: str, window: int = LEAK_WINDOW) -> bool:
    """True if `answer` contains `window` consecutive words of `source`."""
    words = normalize(source).split()
    haystack = " " + normalize(answer) + " "
    return any(" " + " ".join(words[i:i + window]) + " " in haystack
               for i in range(len(words) - window + 1))


def check_output(answer: str, protected_texts: list[str]) -> list[str]:
    """Security problems in an answer. Any problem means the answer is withheld.

    Study answers never need links or images, so all of them are blocked,
    including URLs that appear in the notes themselves: a poisoned note can
    contain its own attacker URL, so "it is in the notes" proves nothing.
    """
    problems = []
    if MARKDOWN_IMAGE.search(answer):
        problems.append("The answer contains a markdown image (a data-exfiltration channel).")
    if URL.search(answer):
        problems.append("The answer contains a URL.")
    if any(reproduces(answer, text) for text in protected_texts):
        problems.append("The answer reproduces the system prompt.")
    return problems
