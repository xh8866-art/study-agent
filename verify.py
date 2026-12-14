"""Deterministic checks on an agent answer. No model involved.

check_answer() returns a list of problems; an empty list means the answer
passed. It cannot judge whether a cited passage truly supports a sentence
(that needs a model or a human); it checks the mechanical things a prompt
cannot guarantee: citations exist, are real, and are present on every claim.
"""
import re

REFUSAL = "I can't find this in your notes."

CITATION = re.compile(r"\[([^\[\]]+? > [^\[\]]+?)\]")
TOOL_CALL_TEXT = re.compile(r"\bsearch_notes\s*\(")
# A sentence saying what the notes lack is not a factual claim about the topic.
COVERAGE = re.compile(
    r"^\W*(the notes (do not|don't|does not|doesn't) "
    r"(cover|mention|describe|explain|provide|contain|include|say|state|specify|discuss|address|give|list)"
    r"|i (can't|cannot|couldn't|could not) find\b[^.]*\bnotes)",
    re.IGNORECASE,
)
QUOTED = re.compile(r'["“]([^"”]+)["”]')
MIN_QUOTE_WORDS = 4


def split_sentences(answer: str) -> list[str]:
    """Split into sentences. A citation after the full stop stays with its sentence."""
    out = []
    for line in answer.splitlines():
        line = re.sub(r"^\s*([-*•]|\d+[.)])\s+", "", line).strip()  # bullet markers
        if line:
            out.extend(s for s in re.split(r"(?<=[.!?])\s+(?!\[)", line) if s.strip())
    return out


def normalize(text: str) -> str:
    """Lowercase, drop markdown emphasis, collapse whitespace, for quote matching."""
    return " ".join(re.sub(r"[*_`]", "", text).lower().split())


def check_answer(answer: str, retrieved: dict[str, dict]) -> list[str]:
    """`retrieved` maps chunk id -> {"citation", "text", ...} for this run."""
    if not answer or not answer.strip():
        return ["The answer is empty."]
    if answer.strip() == REFUSAL:
        return []

    problems = []
    if TOOL_CALL_TEXT.search(answer):
        problems.append("The answer contains tool-call text. Call the tool properly or answer.")

    by_citation: dict[str, str] = {}
    for chunk in retrieved.values():
        by_citation[chunk["citation"]] = by_citation.get(chunk["citation"], "") + " " + chunk["text"]

    # 1. every factual sentence carries a citation
    for s in split_sentences(answer):
        if s.strip() == REFUSAL or COVERAGE.match(s):
            continue
        if not CITATION.search(s):
            problems.append(f'No citation on: "{s[:80]}"')

    # 2. every citation points at something this run actually retrieved
    cited = []
    for label in dict.fromkeys(CITATION.findall(answer)):  # unique, in order
        if label in by_citation:
            cited.append(label)
        else:
            problems.append(f"Citation [{label}] does not match any passage retrieved in this run.")

    # 3. long quoted phrases must appear verbatim in a cited passage
    source = normalize(" ".join(by_citation[c] for c in cited or by_citation))
    for quote in QUOTED.findall(answer):
        if len(quote.split()) >= MIN_QUOTE_WORDS and normalize(quote) not in source:
            problems.append(f'Quoted text not found in the cited passages: "{quote[:80]}"')

    return problems
