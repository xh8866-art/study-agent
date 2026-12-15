"""Single entry point for all model calls.

Every other module calls chat() or complete(); none talk to a provider
directly. That keeps providers swappable and puts caching and retries in
one place.
"""
import hashlib
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI, RateLimitError

load_dotenv()

CACHE_DIR = Path(".cache")
MAX_RETRIES = 5
DEFAULT_MODEL = "databricks-llama-4-maverick"  # override with MODEL in .env


def default_model() -> str:
    return os.environ.get("MODEL") or DEFAULT_MODEL


def _make_client() -> OpenAI:
    # Databricks Foundation Model APIs speak the OpenAI protocol.
    missing = [k for k in ("DATABRICKS_HOST", "DATABRICKS_TOKEN") if not os.environ.get(k)]
    if missing:
        raise RuntimeError(
            f"Missing {', '.join(missing)}. Copy .env.example to .env and fill in your "
            "Databricks workspace URL and access token."
        )
    return OpenAI(
        api_key=os.environ["DATABRICKS_TOKEN"],
        base_url=os.environ["DATABRICKS_HOST"].rstrip("/") + "/serving-endpoints",
    )


def _cache_path(payload: dict) -> Path:
    # Same request -> same hash -> same file.
    blob = json.dumps(payload, sort_keys=True).encode()
    return CACHE_DIR / (hashlib.sha256(blob).hexdigest() + ".json")


def _parse(resp) -> dict:
    """Reduce a provider response to plain JSON-safe data."""
    msg = resp.choices[0].message
    usage = resp.usage
    return {
        "content": msg.content,  # None when the model only made tool calls
        "tool_calls": [
            # `arguments` stays a JSON string, exactly as the model wrote it
            {"id": t.id, "name": t.function.name, "arguments": t.function.arguments}
            for t in (msg.tool_calls or [])
        ],
        "usage": {
            "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
            "completion_tokens": getattr(usage, "completion_tokens", 0) or 0,
        },
    }


def chat(messages: list[dict], tools: list[dict] | None = None,
         model: str | None = None, max_tokens: int = 1000,
         temperature: float = 0.0) -> dict:
    """Send a chat request. Returns {"content", "tool_calls", "usage"}.

    Responses are cached on disk, and the cached `usage` is returned on a hit.
    So a replayed run reports the same token counts as the original, which
    keeps any token budget deterministic even though no API call was made.
    """
    payload = {
        "model": model or default_model(),
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if tools:  # only when used, so tool-free requests keep their cache keys
        payload["tools"] = tools

    path = _cache_path(payload)
    if path.exists():
        cached = json.loads(path.read_text())
        if "response" in cached:  # older entries (plain text only) count as a miss
            return cached["response"]

    client = _make_client()
    for attempt in range(MAX_RETRIES):
        try:
            resp = client.chat.completions.create(**payload)
            break
        except RateLimitError:
            if attempt == MAX_RETRIES - 1:
                raise
            time.sleep(2 ** attempt)  # 1s, 2s, 4s, 8s

    result = _parse(resp)
    CACHE_DIR.mkdir(exist_ok=True)
    path.write_text(json.dumps({"request": payload, "response": result}, indent=2))
    return result


def complete(messages: list[dict], model: str | None = None,
             max_tokens: int = 1000, temperature: float = 0.0) -> str:
    """Return just the reply text, for callers that never use tools."""
    reply = chat(messages, model=model, max_tokens=max_tokens, temperature=temperature)
    return reply["content"] or ""
