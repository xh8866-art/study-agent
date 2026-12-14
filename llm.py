"""Single entry point for all model calls.

Every other module calls complete(); none talk to a provider directly.
That keeps providers swappable and puts caching and retries in one place.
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


def _make_client() -> OpenAI:
    # Databricks Foundation Model APIs speak the OpenAI protocol.
    return OpenAI(
        api_key=os.environ["DATABRICKS_TOKEN"],
        base_url=os.environ["DATABRICKS_HOST"] + "/serving-endpoints",
    )


def _cache_path(payload: dict) -> Path:
    # Same request -> same hash -> same file.
    blob = json.dumps(payload, sort_keys=True).encode()
    return CACHE_DIR / (hashlib.sha256(blob).hexdigest() + ".json")


def complete(messages: list[dict], model: str | None = None,
             max_tokens: int = 1000, temperature: float = 0.0) -> str:
    """Return the model's reply text for a list of chat messages."""
    payload = {
        "model": model or os.environ["MODEL"],
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }

    path = _cache_path(payload)
    if path.exists():
        return json.loads(path.read_text())["text"]

    client = _make_client()
    for attempt in range(MAX_RETRIES):
        try:
            resp = client.chat.completions.create(**payload)
            break
        except RateLimitError:
            if attempt == MAX_RETRIES - 1:
                raise
            time.sleep(2 ** attempt)  # 1s, 2s, 4s, 8s

    text = resp.choices[0].message.content
    CACHE_DIR.mkdir(exist_ok=True)
    path.write_text(json.dumps({"request": payload, "text": text}, indent=2))
    return text
