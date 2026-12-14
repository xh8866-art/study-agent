"""The agent loop: ask the model, run any tool it requests, repeat until it answers.

Hard caps keep a free-tier run bounded: a maximum number of model calls and
a token budget. Hitting a cap ends the run with a clear status; it never
raises and never presents a partial result as a finished answer.
"""
import json
from dataclasses import dataclass, field

import llm
from index import DB_PATH
from tools import SEARCH_NOTES_SPEC, format_results, search_notes
from verify import REFUSAL, check_answer

MAX_STEPS = 5          # model calls per question
TOKEN_BUDGET = 8000    # prompt + completion tokens per question
MAX_REPLY_TOKENS = 700
MAX_REVISIONS = 1      # corrective retries when an answer fails verification

SYSTEM_PROMPT = f"""You are a study assistant. You answer using ONLY the student's lecture notes, which you can search with the search_notes tool.

Rules:
1. Always call search_notes before answering. If a search finds nothing useful, try once more with different keywords.
2. Use only facts stated in the passages the tool returned. Do not add facts from general knowledge, even if you are sure they are true. Never speculate or say what "can be inferred".
3. End every factual sentence with a citation in square brackets, copied exactly from the passage label, for example [week2_airflow_orchestration.md > Idempotency].
4. If the search returns NO RESULTS, or none of the passages help answer ANY part of the question, reply with exactly: {REFUSAL}
5. If the notes answer only PART of the question, do NOT use that refusal sentence. Answer the covered part with citations, then add one sentence naming the part the notes do not cover. If the notes answer the whole question, do not mention coverage at all.
6. Keep answers short."""


@dataclass
class AgentResult:
    # "answered": passed verification. "unverified": answer text exists but
    # still failed checks after a retry (see `problems`). "step_limit" /
    # "token_limit": stopped by a cap, no answer.
    status: str
    answer: str | None = None
    problems: list[str] = field(default_factory=list)
    tokens: int = 0
    steps: list[dict] = field(default_factory=list)      # trace of tool calls
    retrieved: dict[str, dict] = field(default_factory=dict)  # chunk id -> chunk


def _run_tool(call: dict, db_path, retrieved: dict) -> tuple[str, dict]:
    """Execute one tool call. Returns (text for the model, trace entry).

    Problems are reported back to the model as text so it can correct itself,
    instead of crashing the run.
    """
    entry = {"tool": call["name"], "arguments": call["arguments"],
             "result_ids": [], "error": None}
    if call["name"] != "search_notes":
        entry["error"] = "unknown tool"
        return f"ERROR: unknown tool '{call['name']}'. Use search_notes.", entry
    try:
        args = json.loads(call["arguments"])
        query = args["query"]
        if not isinstance(query, str):
            raise TypeError("query must be a string")
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        entry["error"] = f"bad arguments: {exc}"
        return ('ERROR: arguments must be JSON like {"query": "keywords"}. '
                f"Problem: {exc}"), entry

    results = search_notes(query, db_path=db_path)
    for r in results:
        retrieved[r["id"]] = r
    entry["result_ids"] = [r["id"] for r in results]
    return format_results(results), entry


def run(question: str, max_steps: int = MAX_STEPS, token_budget: int = TOKEN_BUDGET,
        db_path=DB_PATH, model: str | None = None) -> AgentResult:
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": question}]
    result = AgentResult(status="step_limit")
    revisions = 0
    last_prompt = 0  # every call re-sends the whole history, so the next prompt
                     # is at least as big as the last one

    for _ in range(max_steps):
        if result.tokens + last_prompt + MAX_REPLY_TOKENS > token_budget:
            result.status = "token_limit"
            return result

        reply = llm.chat(messages, tools=[SEARCH_NOTES_SPEC], model=model,
                         max_tokens=MAX_REPLY_TOKENS)
        usage = reply["usage"]
        result.tokens += usage["prompt_tokens"] + usage["completion_tokens"]
        last_prompt = usage["prompt_tokens"]

        if not reply["tool_calls"]:
            answer = reply["content"] or ""
            problems = check_answer(answer, result.retrieved)
            if not problems:
                result.status, result.answer, result.problems = "answered", answer, []
                return result
            if revisions >= MAX_REVISIONS:  # already retried once: report honestly
                result.status, result.answer, result.problems = "unverified", answer, problems
                return result
            revisions += 1
            messages.append({"role": "assistant", "content": answer})
            messages.append({"role": "user", "content": (
                "Your answer failed these checks:\n- " + "\n- ".join(problems) +
                "\nRewrite it. End every factual sentence with a citation copied exactly "
                "from a passage label, use only retrieved passages, and make no "
                f"claims beyond them. If the notes do not answer, reply exactly: {REFUSAL}")})
            result.steps.append({"tool": None, "revision": revisions, "problems": problems,
                                 "arguments": "", "result_ids": [], "error": None})
            continue

        # Echo the model's tool request, then answer each call with a tool message.
        messages.append({
            "role": "assistant", "content": reply["content"],
            "tool_calls": [
                {"id": c["id"], "type": "function",
                 "function": {"name": c["name"], "arguments": c["arguments"]}}
                for c in reply["tool_calls"]
            ],
        })
        for call in reply["tool_calls"]:
            text, entry = _run_tool(call, db_path, result.retrieved)
            result.steps.append(entry)
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": text})

    return result  # ran out of steps


if __name__ == "__main__":
    import sys
    from chunker import chunk_sections
    from index import build_index
    from loader import load_folder

    build_index(chunk_sections(load_folder("sample_notes")))
    res = run(" ".join(sys.argv[1:]) or "What is idempotency?")
    print(f"status: {res.status}   tokens: {res.tokens}")
    for i, s in enumerate(res.steps, 1):
        if s["tool"] is None:
            print(f"  step {i}: answer rejected, asked to revise: {s['problems']}")
        else:
            print(f"  step {i}: {s['tool']}({s['arguments']}) -> {s['result_ids'] or s['error']}")
    if res.problems:
        print(f"  UNVERIFIED, remaining problems: {res.problems}")
    print(f"\n{res.answer}")
