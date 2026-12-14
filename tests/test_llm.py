"""llm.py tests: caching and retry, using a fake client. No network, no API."""
from types import SimpleNamespace

import openai
import pytest

try:
    import httpx2 as httpx  # the openai version pinned here uses this name
except ImportError:
    import httpx

import llm

MSGS = [{"role": "user", "content": "hi"}]


def rate_limit() -> openai.RateLimitError:
    resp = httpx.Response(429, request=httpx.Request("POST", "https://example.invalid"))
    return openai.RateLimitError("rate limited", response=resp, body=None)


class FakeClient:
    """Plays back a script: each item is a reply string or an exception to raise."""

    def __init__(self, script):
        self.script, self.calls = list(script), 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **payload):
        self.calls += 1
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=item))])


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Isolated cache dir, recorded (not real) sleeps, and a way to install a fake client."""
    sleeps = []
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(llm.time, "sleep", sleeps.append)

    def install(script):
        fake = FakeClient(script)
        monkeypatch.setattr(llm, "_make_client", lambda: fake)
        return fake

    return SimpleNamespace(install=install, sleeps=sleeps, cache=tmp_path / "cache")


def test_second_identical_call_comes_from_cache(env):
    fake = env.install(["hello"])
    assert llm.complete(MSGS, model="m") == "hello"
    assert llm.complete(MSGS, model="m") == "hello"
    assert fake.calls == 1
    assert len(list(env.cache.glob("*.json"))) == 1


@pytest.mark.parametrize("change", [
    {"model": "other"},
    {"temperature": 0.7},
    {"max_tokens": 5},
])
def test_changed_request_is_a_cache_miss(env, change):
    fake = env.install(["a", "b"])
    llm.complete(MSGS, model="m")
    kwargs = {"model": "m", **change}
    assert llm.complete(MSGS, **kwargs) == "b"
    assert fake.calls == 2


def test_different_messages_are_a_cache_miss(env):
    fake = env.install(["a", "b"])
    llm.complete(MSGS, model="m")
    llm.complete([{"role": "user", "content": "other"}], model="m")
    assert fake.calls == 2


def test_retries_rate_limit_then_succeeds_with_backoff(env):
    fake = env.install([rate_limit(), rate_limit(), "ok"])
    assert llm.complete(MSGS, model="m") == "ok"
    assert fake.calls == 3
    assert env.sleeps == [1, 2]  # exponential: 2**0, 2**1


def test_gives_up_after_max_retries_and_caches_nothing(env):
    fake = env.install([rate_limit() for _ in range(llm.MAX_RETRIES)])
    with pytest.raises(openai.RateLimitError):
        llm.complete(MSGS, model="m")
    assert fake.calls == llm.MAX_RETRIES
    assert env.sleeps == [1, 2, 4, 8]  # no sleep after the final failure
    assert not env.cache.exists() or not list(env.cache.glob("*.json"))


def test_other_errors_are_not_retried(env):
    fake = env.install([ValueError("bad request")])
    with pytest.raises(ValueError):
        llm.complete(MSGS, model="m")
    assert fake.calls == 1
    assert env.sleeps == []
