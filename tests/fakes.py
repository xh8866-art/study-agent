"""A scripted stand-in for the model, shared by tests that drive the agent loop."""
import json


def say(text, prompt=100, completion=20):
    return {"content": text, "tool_calls": [],
            "usage": {"prompt_tokens": prompt, "completion_tokens": completion}}


def call(query=None, arguments=None, name="search_notes", prompt=100, completion=20):
    args = arguments if arguments is not None else json.dumps({"query": query})
    return {"content": None,
            "tool_calls": [{"id": "call_1", "name": name, "arguments": args}],
            "usage": {"prompt_tokens": prompt, "completion_tokens": completion}}


class FakeModel:
    """Plays back scripted replies and snapshots the messages of every call."""

    def __init__(self, script):
        self.script, self.seen = list(script), []

    def chat(self, messages, tools=None, model=None, max_tokens=0, temperature=0.0):
        self.seen.append(json.loads(json.dumps(messages)))
        return self.script.pop(0)
