"""Test-wide setup: the suite must never write run logs into the real logs/ folder."""
import pytest

import runlog


@pytest.fixture(autouse=True)
def no_run_log(monkeypatch):
    monkeypatch.setattr(runlog, "LOG_PATH", None)
