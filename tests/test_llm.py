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


def tool_call(name: str, arguments: str, call_id: str = "call_1") -> dict:
    """A scripted reply in which the model asks for a tool instead of answering."""
    return {"content": None, "tool_calls": [(call_id, name, arguments)]}


class FakeClient:
    """Plays back a script. Each item is a reply string, a tool_call(...) dict,
    or an exception to raise. Every reply reports 10 prompt + 5 completion tokens."""

    def __init__(self, script):
        self.script, self.calls, self.payloads = list(script), 0, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **payload):
        self.calls += 1
        self.payloads.append(payload)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, str):
            item = {"content": item, "tool_calls": []}
        msg = SimpleNamespace(
            content=item["content"],
            tool_calls=[
                SimpleNamespace(id=i, function=SimpleNamespace(name=n, arguments=a))
                for i, n, a in item["tool_calls"]
            ] or None,  # the real client uses None when there are no tool calls
        )
        usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=usage)


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Isolated cache dir, recorded (not real) sleeps, and a way to install a fake client."""
    sleeps, used = [], []
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(llm.time, "sleep", sleeps.append)

    def install(script):
        fake = FakeClient(script)
        used.clear()
        monkeypatch.setattr(llm, "_make_client", lambda provider="databricks": used.append(provider) or fake)
        return fake

    return SimpleNamespace(install=install, sleeps=sleeps, cache=tmp_path / "cache", providers=used)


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


# --- chat(): tool calls and usage ---------------------------------------

TOOLS = [{"type": "function", "function": {"name": "search_notes"}}]


def test_chat_returns_tool_call_and_usage(env):
    env.install([tool_call("search_notes", '{"query": "shuffle"}')])
    reply = llm.chat(MSGS, tools=TOOLS, model="m")
    assert reply["content"] is None
    assert reply["tool_calls"] == [
        {"id": "call_1", "name": "search_notes", "arguments": '{"query": "shuffle"}'}
    ]
    assert reply["usage"] == {"prompt_tokens": 10, "completion_tokens": 5}


def test_tool_call_reply_is_cached_with_its_usage(env):
    fake = env.install([tool_call("search_notes", '{"query": "shuffle"}')])
    first = llm.chat(MSGS, tools=TOOLS, model="m")
    second = llm.chat(MSGS, tools=TOOLS, model="m")
    assert second == first  # same tool calls and same usage on replay
    assert fake.calls == 1


def test_tools_are_part_of_the_cache_key(env):
    fake = env.install(["plain", tool_call("search_notes", "{}")])
    llm.chat(MSGS, model="m")
    reply = llm.chat(MSGS, tools=TOOLS, model="m")
    assert fake.calls == 2
    assert reply["tool_calls"][0]["name"] == "search_notes"


def test_tools_are_sent_only_when_given(env):
    fake = env.install(["a", "b"])
    llm.chat(MSGS, model="m")
    llm.chat(MSGS, tools=TOOLS, model="m", max_tokens=7)
    assert "tools" not in fake.payloads[0]
    assert fake.payloads[1]["tools"] == TOOLS


def test_complete_returns_plain_text_and_empty_string_for_tool_only_reply(env):
    env.install(["hello", tool_call("search_notes", "{}")])
    assert llm.complete(MSGS, model="m") == "hello"
    assert llm.complete([{"role": "user", "content": "x"}], model="m") == ""


def test_old_text_only_cache_entry_is_treated_as_a_miss(env):
    fake = env.install(["fresh"])
    payload = {"model": "m", "messages": MSGS, "max_tokens": 1000, "temperature": 0.0}
    path = llm._cache_path(payload)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"request": {}, "text": "stale"}')  # the Day 1 cache format
    assert llm.complete(MSGS, model="m") == "fresh"
    assert fake.calls == 1


# --- providers ---------------------------------------------------------------------

@pytest.mark.parametrize("model, provider", [
    ("gemini-3.5-flash", "gemini"), ("Gemini-2.5-Flash-Lite", "gemini"),
    ("databricks-llama-4-maverick", "databricks"), ("anything-else", "databricks"),
])
def test_provider_follows_the_model_name(model, provider):
    assert llm.provider_of(model) == provider


def test_gemini_models_use_the_gemini_client_and_turn_thinking_off(env):
    fake = env.install(["hi"])
    llm.complete(MSGS, model="gemini-3.5-flash")
    assert env.providers == ["gemini"]
    assert fake.payloads[0]["reasoning_effort"] == "none"


def test_gemini_lite_models_keep_default_thinking_because_they_reject_the_setting(env):
    fake = env.install(["hi"])
    llm.complete(MSGS, model="gemini-3.1-flash-lite")
    assert "reasoning_effort" not in fake.payloads[0]


def test_a_thought_signature_on_a_tool_call_is_kept(env):
    fake = env.install([tool_call("search_notes", "{}")])
    orig = fake._create
    def with_signature(**payload):
        resp = orig(**payload)
        resp.choices[0].message.tool_calls[0].extra_content = {"google": {"thought_signature": "sig"}}
        return resp
    fake.chat.completions.create = with_signature
    call = llm.chat(MSGS, model="gemini-3.5-flash")["tool_calls"][0]
    assert call["extra_content"] == {"google": {"thought_signature": "sig"}}


def test_tool_calls_without_extra_data_have_no_extra_key(env):
    env.install([tool_call("search_notes", "{}")])
    assert "extra_content" not in llm.chat(MSGS, model="m")["tool_calls"][0]


def test_databricks_requests_are_unchanged_by_the_gemini_support(env):
    fake = env.install(["hi"])
    llm.complete(MSGS, model="databricks-llama-4-maverick")
    assert env.providers == ["databricks"] and "reasoning_effort" not in fake.payloads[0]


def test_gemini_waits_longer_between_retries(env):
    env.install([rate_limit(), rate_limit(), "ok"])
    assert llm.complete(MSGS, model="gemini-3.5-flash") == "ok"
    assert env.sleeps == [5, 10]


def test_a_missing_tool_call_id_is_filled_in(env):
    env.install([tool_call("search_notes", "{}", call_id=None), "done"])
    reply = llm.chat(MSGS, model="gemini-3.5-flash")
    assert reply["tool_calls"][0]["id"] == "call_0"


def test_default_model_follows_the_provider_setting(monkeypatch):
    monkeypatch.delenv("MODEL", raising=False)
    monkeypatch.delenv("JUDGE_MODEL", raising=False)
    monkeypatch.setenv("PROVIDER", "gemini")
    assert llm.default_model() == llm.PROVIDERS["gemini"][0]
    assert llm.default_judge_model() == llm.PROVIDERS["gemini"][1]
    monkeypatch.setenv("MODEL", "gemini-3.5-pro")
    assert llm.default_model() == "gemini-3.5-pro"
    monkeypatch.delenv("PROVIDER")
    monkeypatch.delenv("MODEL")
    assert llm.default_model() == llm.DEFAULT_MODEL


def test_unknown_provider_is_a_clear_error(monkeypatch):
    monkeypatch.setenv("PROVIDER", "openai")
    monkeypatch.delenv("MODEL", raising=False)
    with pytest.raises(RuntimeError, match="PROVIDER must be one of"):
        llm.default_model()


def daily_quota(model="gemini-3.5-flash"):
    resp = httpx.Response(429, request=httpx.Request("POST", "https://example.invalid"))
    body = [{"error": {"message": "Quota exceeded ... Generate content requests per day limit exceeded on "
                                  "Free Tier. Please retry in 3h54m12.72011276s."}}]
    return openai.RateLimitError("quota", response=resp, body=body)


def test_a_daily_quota_error_fails_fast_with_a_readable_message(env):
    fake = env.install([daily_quota(), "never reached"])
    with pytest.raises(llm.QuotaExceeded, match=r"gemini-3.5-flash is used up.*3h54m12.*Databricks"):
        llm.complete(MSGS, model="gemini-3.5-flash")
    assert fake.calls == 1 and env.sleeps == []


def test_a_per_minute_limit_is_still_retried(env):
    env.install([rate_limit(), "ok"])
    assert llm.complete(MSGS, model="gemini-3.5-flash") == "ok"
