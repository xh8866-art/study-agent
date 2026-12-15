"""Single entry point for all model calls.

Every other module calls chat() or complete(); none talk to a provider
directly. That keeps providers swappable and puts caching and retries in
one place.

Two providers, both through the OpenAI-compatible protocol:
  databricks  Foundation Model APIs (the default)
  gemini      Google AI Studio's OpenAI-compatible endpoint (free tier)
The provider follows the model name: names starting with "gemini" go to Gemini,
everything else to Databricks. PROVIDER in .env picks which provider's default
model is used when MODEL is not set.
"""
import hashlib
import json
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI, RateLimitError

load_dotenv()

CACHE_DIR = Path(".cache")
MAX_RETRIES = 5
DEFAULT_MODEL = "databricks-llama-4-maverick"  # override with MODEL in .env
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
PROVIDERS = {
    # name: (default chat model, default judge model, first retry delay in seconds)
    "databricks": (DEFAULT_MODEL, "databricks-meta-llama-3-3-70b-instruct", 1),
    # The Gemini free tier allows only a few requests a minute, so wait longer.
    "gemini": ("gemini-3.5-flash", "gemini-3.1-flash-lite", 5),
}


class QuotaExceeded(RuntimeError):
    """A daily quota is used up. Waiting a few seconds will not help, so do not retry."""


def _daily_quota_message(err: RateLimitError, model: str) -> str | None:
    """A readable message if this 429 is a per-day limit (Gemini's free tier has one), else None."""
    text = str(getattr(err, "body", None) or err)
    if "per day" not in text.lower() and "perday" not in text.lower():
        return None
    wait = re.search(r"retry in ([0-9hms.]+)", text)
    when = f" It resets in about {wait.group(1).split('.')[0]}." if wait else ""
    return (f"The free daily request quota for {model} is used up.{when} "
            "Wait, pick another model, or switch to Databricks (MODEL in .env).")


def provider_of(model: str) -> str:
    return "gemini" if model.lower().startswith("gemini") else "databricks"


def default_provider() -> str:
    name = (os.environ.get("PROVIDER") or "databricks").lower()
    if name not in PROVIDERS:
        raise RuntimeError(f"PROVIDER must be one of {', '.join(PROVIDERS)}, not {name!r}.")
    return name


def default_model() -> str:
    return os.environ.get("MODEL") or PROVIDERS[default_provider()][0]


def default_judge_model() -> str:
    """A different model from the chat model where possible, to reduce self-grading."""
    return os.environ.get("JUDGE_MODEL") or PROVIDERS[default_provider()][1]


def _make_client(provider: str = "databricks") -> OpenAI:
    if provider == "gemini":
        if not os.environ.get("GEMINI_API_KEY"):
            raise RuntimeError(
                "Missing GEMINI_API_KEY. Create a free key in Google AI Studio "
                "(aistudio.google.com/apikey) and add it to .env."
            )
        return OpenAI(api_key=os.environ["GEMINI_API_KEY"], base_url=GEMINI_BASE_URL)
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


def _tool_call(t, i: int) -> dict:
    # `arguments` stays a JSON string, exactly as the model wrote it. Gemini's
    # compatibility layer can leave the id empty, and the message carrying the
    # tool result needs one, so make one up.
    call = {"id": t.id or f"call_{i}", "name": t.function.name, "arguments": t.function.arguments}
    # Gemini 3 attaches a "thought signature" to each tool call and rejects the
    # next request if it is not sent back unchanged. Keep whatever extra data came.
    extra = getattr(t, "extra_content", None) or (getattr(t, "model_extra", None) or {}).get("extra_content")
    if extra:
        call["extra_content"] = extra
    return call


def _parse(resp) -> dict:
    """Reduce a provider response to plain JSON-safe data."""
    msg = resp.choices[0].message
    usage = resp.usage
    return {
        "content": msg.content,  # None when the model only made tool calls
        "tool_calls": [_tool_call(t, i) for i, t in enumerate(msg.tool_calls or [])],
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
    model = model or default_model()
    provider = provider_of(model)
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if tools:  # only when used, so tool-free requests keep their cache keys
        payload["tools"] = tools
    if provider == "gemini" and "lite" not in model.lower():
        # Gemini "thinks" by default and the thinking tokens count against
        # max_tokens, which can leave the reply empty. Turn it off. The "lite"
        # models reject this setting (HTTP 400), so they keep their default.
        payload["reasoning_effort"] = "none"

    path = _cache_path(payload)
    if path.exists():
        cached = json.loads(path.read_text())
        if "response" in cached:  # older entries (plain text only) count as a miss
            return cached["response"]

    client = _make_client(provider)
    first_delay = PROVIDERS[provider][2]
    for attempt in range(MAX_RETRIES):
        try:
            resp = client.chat.completions.create(**payload)
            break
        except RateLimitError as err:
            message = _daily_quota_message(err, model)
            if message:
                raise QuotaExceeded(message) from err
            if attempt == MAX_RETRIES - 1:
                raise
            time.sleep(first_delay * 2 ** attempt)  # databricks 1, 2, 4, 8s; gemini 5, 10, 20, 40s

    result = _parse(resp)
    CACHE_DIR.mkdir(exist_ok=True)
    path.write_text(json.dumps({"request": payload, "response": result}, indent=2))
    return result


def complete(messages: list[dict], model: str | None = None,
             max_tokens: int = 1000, temperature: float = 0.0) -> str:
    """Return just the reply text, for callers that never use tools."""
    reply = chat(messages, model=model, max_tokens=max_tokens, temperature=temperature)
    return reply["content"] or ""
