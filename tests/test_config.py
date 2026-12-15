"""Setup a stranger relies on after cloning: defaults, errors, and .env.example."""
from pathlib import Path
from types import SimpleNamespace

import pytest

import evals
import llm


def parse_env(path: str) -> dict[str, str]:
    out = {}
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            out[key.strip()] = value.strip()
    return out


class FakeClient:
    def __init__(self):
        self.payloads = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **payload):
        self.payloads.append(payload)
        msg = SimpleNamespace(content="ok", tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)],
                               usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1))


@pytest.fixture
def fake(monkeypatch, tmp_path):
    client = FakeClient()
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(llm, "_make_client", lambda provider="databricks": client)
    return client


# --- model default and override ---------------------------------------------

def test_model_defaults_when_env_has_no_model(monkeypatch, fake):
    monkeypatch.delenv("MODEL", raising=False)
    llm.complete([{"role": "user", "content": "hi"}])
    assert fake.payloads[0]["model"] == llm.DEFAULT_MODEL == "databricks-llama-4-maverick"


def test_model_env_var_overrides_the_default(monkeypatch, fake):
    monkeypatch.setenv("MODEL", "some-other-endpoint")
    llm.complete([{"role": "user", "content": "hi"}])
    assert fake.payloads[0]["model"] == "some-other-endpoint"


def test_blank_model_env_var_falls_back_to_the_default(monkeypatch):
    monkeypatch.setenv("MODEL", "")
    assert llm.default_model() == llm.DEFAULT_MODEL


# --- credentials ------------------------------------------------------------

def test_missing_credentials_give_an_actionable_error(monkeypatch):
    monkeypatch.delenv("DATABRICKS_HOST", raising=False)
    monkeypatch.delenv("DATABRICKS_TOKEN", raising=False)
    with pytest.raises(RuntimeError) as err:
        llm._make_client()
    message = str(err.value)
    assert "DATABRICKS_HOST" in message and "DATABRICKS_TOKEN" in message and ".env.example" in message


def test_only_the_missing_credential_is_named(monkeypatch):
    monkeypatch.setenv("DATABRICKS_HOST", "https://x.cloud.databricks.com")
    monkeypatch.delenv("DATABRICKS_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="DATABRICKS_TOKEN") as err:
        llm._make_client()
    assert "DATABRICKS_HOST" not in str(err.value)


@pytest.mark.parametrize("host", ["https://x.cloud.databricks.com", "https://x.cloud.databricks.com/"])
def test_trailing_slash_in_host_is_harmless(monkeypatch, host):
    monkeypatch.setenv("DATABRICKS_HOST", host)
    monkeypatch.setenv("DATABRICKS_TOKEN", "t")
    url = str(llm._make_client().base_url)
    assert url.rstrip("/") == "https://x.cloud.databricks.com/serving-endpoints"


# --- .env.example ---------------------------------------------------------------

def test_env_example_documents_every_setting_the_code_reads():
    env = parse_env(".env.example")
    assert {"DATABRICKS_HOST", "DATABRICKS_TOKEN", "MODEL", "JUDGE_MODEL", "PROVIDER", "GEMINI_API_KEY"} <= set(env)


def test_env_example_defaults_match_the_code():
    env = parse_env(".env.example")
    assert env["MODEL"] == llm.DEFAULT_MODEL
    assert env["JUDGE_MODEL"] == llm.PROVIDERS["databricks"][1]


def test_env_example_contains_placeholders_not_real_values():
    env = parse_env(".env.example")
    assert "your-workspace" in env["DATABRICKS_HOST"]
    assert env["DATABRICKS_TOKEN"] == "paste-your-token-here"
    assert not env["DATABRICKS_TOKEN"].startswith("dapi")


def test_env_example_is_committed_but_env_is_ignored():
    import subprocess
    tracked = subprocess.run(["git", "ls-files", ".env.example", ".env"],
                             capture_output=True, text=True).stdout.split()
    assert ".env.example" in tracked and ".env" not in tracked


def test_gemini_needs_its_key_and_says_how_to_get_one(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY.*aistudio"):
        llm._make_client("gemini")


def test_gemini_client_points_at_the_openai_compatible_endpoint(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert str(llm._make_client("gemini").base_url).startswith("https://generativelanguage.googleapis.com/v1beta/openai")


def test_env_example_gemini_key_is_a_placeholder():
    env = parse_env(".env.example")
    assert env["GEMINI_API_KEY"] == "paste-your-key-here" and env["PROVIDER"] == "databricks"
