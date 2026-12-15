"""Quiz generation, grounded one chunk at a time.

The model sees a single passage and writes multiple-choice questions about
it, each with an `evidence` quote. Code (not the model) attaches the citation
and then validates every question deterministically; only questions that pass
reach the quiz. Rejected ones are kept, with reasons, so the pass rate can be
reported honestly.
"""
import json
import random
import re
from dataclasses import dataclass, field

import llm
from chunker import Chunk
from verify import normalize

LETTERS = "ABCD"
MIN_EVIDENCE_WORDS = 4
MIN_CHUNK_WORDS = 20  # too little text to ask a fair question about

SYSTEM = ("You write study quiz questions from ONE passage of lecture notes. "
          "Use only the passage. Reply with JSON only, no other text.")

PROMPT = """Passage:
\"\"\"
{text}
\"\"\"

Write {n} multiple-choice question(s) about this passage. Reply as JSON:
{{"questions": [{{"question": "...", "options": {{"A": "...", "B": "...", "C": "...", "D": "..."}},
"answer": "A", "evidence": "..."}}]}}

Rules:
- Exactly one option is correct, according to the passage. The other three are plausible but clearly wrong according to the passage.
- "evidence" must be an exact quote of 4 to 30 words copied word for word from the passage that proves the correct answer.
- The question must be answerable from the passage alone. Never write "the passage", "the text" or "the notes" in the question or options."""

REFERS_TO_SOURCE = re.compile(r"\bthe (passage|text|notes|excerpt)\b", re.IGNORECASE)


@dataclass
class QuizResult:
    items: list[dict] = field(default_factory=list)     # passed every check
    rejected: list[dict] = field(default_factory=list)  # each has "problems"

    @property
    def attempted(self) -> int:
        return len(self.items) + len(self.rejected)


def parse_quiz_json(text: str | None) -> dict | None:
    """Pull a JSON object out of a reply, tolerating code fences and chatter."""
    if not text:
        return None
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def validate_item(item: object, chunk: Chunk) -> list[str]:
    """Deterministic checks on one generated question. Empty list = passed."""
    if not isinstance(item, dict):
        return ["item is not an object"]
    problems = []
    question, options = item.get("question"), item.get("options")
    answer, evidence = item.get("answer"), item.get("evidence")

    if not isinstance(question, str) or not question.strip():
        problems.append("missing question")
    options_ok = (isinstance(options, dict) and sorted(options) == list(LETTERS)
                  and all(isinstance(v, str) and v.strip() for v in options.values()))
    if not options_ok:
        problems.append("options must be exactly A, B, C, D with non-empty text")
    elif len({normalize(v) for v in options.values()}) < 4:
        problems.append("options are not all distinct")
    if answer not in tuple(LETTERS):
        problems.append("answer is not one of A, B, C, D")
    elif options_ok and answer not in options:
        problems.append("answer does not match an option")

    if not isinstance(evidence, str) or len(evidence.split()) < MIN_EVIDENCE_WORDS:
        problems.append(f"evidence missing or under {MIN_EVIDENCE_WORDS} words")
    elif normalize(evidence) not in normalize(chunk.text):
        problems.append("evidence is not a verbatim quote from the passage")

    text = " ".join([question if isinstance(question, str) else ""] +
                    [v for v in (options.values() if options_ok else []) if isinstance(v, str)])
    if REFERS_TO_SOURCE.search(text):
        problems.append('refers to "the passage/text/notes"')
    return problems


def place_options(item: dict, position: int, seed: str) -> tuple[dict, str]:
    """Models favour certain answer letters, and plain random shuffling can still
    leave a small quiz lopsided. So the correct option goes to letter
    LETTERS[position % 4], round-robin across the quiz, and only the wrong
    options are shuffled (deterministically, from `seed`).
    """
    correct = item["options"][item["answer"]]
    wrong = [v for k, v in item["options"].items() if k != item["answer"]]
    random.Random(seed).shuffle(wrong)
    letter = LETTERS[position % len(LETTERS)]
    wrong_iter = iter(wrong)
    options = {l: (correct if l == letter else next(wrong_iter)) for l in LETTERS}
    return options, letter


def _ask(chunk: Chunk, n: int, model: str | None) -> dict | None:
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": PROMPT.format(text=chunk.text, n=n)}]
    for _ in range(2):  # one retry if the reply is not usable JSON
        reply = llm.chat(messages, model=model, max_tokens=900)
        data = parse_quiz_json(reply["content"])
        if data is not None and isinstance(data.get("questions"), list):
            return data
        messages += [{"role": "assistant", "content": reply["content"] or ""},
                     {"role": "user", "content": "That was not valid JSON in the requested shape. Reply with the JSON object only."}]
    return None


def generate_quiz(chunks: list[Chunk], per_chunk: int = 2,
                  model: str | None = None, progress=None) -> QuizResult:
    """`progress(done, total)`, if given, is called after each passage (for a UI)."""
    result = QuizResult()
    for done, chunk in enumerate(chunks, 1):
        if progress:
            progress(done - 1, len(chunks))
        if len(chunk.text.split()) < MIN_CHUNK_WORDS:
            continue
        data = _ask(chunk, per_chunk, model)
        base = {"chunk_id": chunk.id, "citation": f"{chunk.source} > {chunk.location}"}
        if data is None:
            result.rejected.append({**base, "problems": ["reply was not valid JSON"]})
            continue
        for i, raw in enumerate(data["questions"][:per_chunk]):
            problems = validate_item(raw, chunk)
            if problems:
                result.rejected.append({**base, "raw": raw, "problems": problems})
                continue
            options, answer = place_options(raw, len(result.items), f"{chunk.id}:{i}")
            result.items.append({**base, "question": raw["question"].strip(),
                                 "options": options, "answer": answer,
                                 "evidence": raw["evidence"].strip()})
    if progress:
        progress(len(chunks), len(chunks))
    return result


def pick_chunks(chunks: list[Chunk], n: int) -> list[Chunk]:
    """About n passages spread evenly across the notes, skipping tiny ones.

    Picks 30% extra, since some generated questions fail validation.
    """
    usable = [c for c in chunks if len(c.text.split()) >= MIN_CHUNK_WORDS]
    want = min(len(usable), max(1, round(n * 1.3)))
    if want >= len(usable):
        return usable
    return [usable[int(i * len(usable) / want)] for i in range(want)]


def render_markdown(items: list[dict], title: str = "Practice quiz") -> str:
    out = [f"# {title}", "", "Every question is generated from, and cited to, your notes.", ""]
    for n, q in enumerate(items, 1):
        out += [f"**{n}. {q['question']}**", ""]
        out += [f"- {letter}) {q['options'][letter]}" for letter in LETTERS]
        out.append("")
    out += ["---", "", "## Answers", ""]
    for n, q in enumerate(items, 1):
        out += [f"{n}. **{q['answer']}**: {q['options'][q['answer']]}  ",
                f"   Source: [{q['citation']}]  ",
                f'   Evidence: "{q["evidence"]}"']
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> None:
    """python quiz.py [QUESTIONS_PER_SECTION] [--notes FOLDER] [--out FILE]"""
    from chunker import chunk_sections, group_units
    from loader import load_folder
    from workspace import not_used_lines, output_target, parse_cli

    cli = parse_cli(argv)
    per = int(cli.rest[0]) if cli.rest and cli.rest[0].isdigit() else 2
    not_used: list = []
    chunks = group_units(chunk_sections(load_folder(cli.notes, skipped=not_used)))
    if not chunks:
        raise SystemExit(f"No readable notes (.md, .txt, .docx, .pdf, .pptx) in {cli.notes}")
    for line in not_used_lines(not_used):
        print(f"  not used: {line}")
    res = generate_quiz(chunks, per_chunk=per)
    print(f"{len(res.items)} of {res.attempted} generated questions passed validation")
    for r in res.rejected:
        print(f"  rejected [{r['citation']}]: {'; '.join(r['problems'])}")
    title = "DS 301 practice quiz (sample notes)" if cli.is_sample else "Practice quiz"
    text = render_markdown(res.items, title)
    target = output_target(cli, "docs/sample_quiz.md")
    if target:
        with open(target, "w") as f:
            f.write(text)
        print(f"wrote {target}")
    else:
        print("\n" + text)


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
