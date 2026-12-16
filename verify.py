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


# --- coverage notes that say nothing the reader asked about -------------------------------

_SHORT_STOP = frozenset("""the and for not but this that with from into about also other what when where which while
would could should does did how why who its has have are was were can may one two use used using work works
notes note cover covers mention mentions describe describes explain explains provide provides contain contains
include includes say says state states specify specifies discuss discusses address addresses give gives list
find full further additional specific specifically details detail beyond potential reasons reason scenarios
scenario ways way implications comparisons comparison difference differences between over under than then
them they their there these those very more most much such only some any each all both either just like
make makes made want need needs good best better once matter matters mattered important importance
help helps helpful useful prefer preferred benefit benefits happen happens works""".split())


def _words(text: str) -> set[str]:
    """Content words cut to 5 letters (so plurals match). Keeps short terms like "dbt"."""
    return {w[:5] for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 3 and w not in _SHORT_STOP}


def drop_unjustified_coverage(answer: str, question: str, retrieved: dict[str, dict]) -> tuple[str, list[str]]:
    """Remove "the notes do not cover ..." sentences that are not about the question.

    Models add generic notes ("the notes do not cover other reasons"), and
    sometimes contradict the answer they just gave. COVERAGE sentences are
    exempt from the citation check, so nothing else looks at them. One is kept
    only if it names a term from the question that none of the retrieved
    passages contain: that is a real gap (a tool the notes never mention).
    The bare refusal sentence is always kept: it is the only signal that part of the
    question is missing. Returns (answer, dropped sentences). Never empties the answer.
    """
    if not answer or answer.strip() == REFUSAL:
        return answer, []
    absent = _words(question) - _words(" ".join(c["text"] for c in retrieved.values()))
    notes = [s for s in split_sentences(answer) if COVERAGE.match(s)]
    dropped = [s for s in notes if s.strip() != REFUSAL and not (_words(s) & absent)]
    kept = answer
    for s in dropped:
        kept = kept.replace(s, "", 1)
    kept = re.sub(r"(?m)^\s*([-*•]|\d+[.)])\s*$\n?", "", kept)   # bullets left empty
    kept = re.sub(r"[ \t]+\n", "\n", kept)
    kept = re.sub(r"\n{3,}", "\n\n", kept).strip()
    if not kept or not any(not COVERAGE.match(s) for s in split_sentences(kept)):
        return answer, []          # only coverage notes: leave as is
    return kept, dropped


# --- shared wording checks (study guide and quiz) ---------------------------------------------

WORD = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset("""
about above after again also another because been before being between both can could
does each else even every from have having here however into just like made make many
more most much must only other over same should since some such than that their them
then there these they this those through under until upon used uses using very want
were what when where which while will with within without would your you are and the
for not but all any may one two its has had how why who per via
""".split())


def terms(text: str) -> set[str]:
    """Content words, reduced to a 5-letter prefix so plurals and endings match."""
    return {w[:5] for w in WORD.findall(text.lower()) if len(w) >= 4 and w not in STOPWORDS}


def novel_share(point: str, passage: str) -> float:
    """Share of the point's content words that never occur in the passage."""
    wanted = terms(point)
    if not wanted:
        return 0.0
    return len(wanted - terms(passage)) / len(wanted)
