"""A scripted stand-in for the Anthropic client, so everything can be tested offline."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class _Block:
    def model_dump(self, exclude_none: bool = True) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None or not exclude_none}


@dataclass
class Text(_Block):
    text: str
    type: str = "text"


@dataclass
class ToolUse(_Block):
    name: str
    input: dict[str, Any]
    id: str = "toolu_1"
    type: str = "tool_use"


@dataclass
class Usage(_Block):
    input_tokens: int = 1000
    output_tokens: int = 200
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


@dataclass
class Response:
    content: list[Any]
    stop_reason: str
    usage: Usage = field(default_factory=Usage)
    model: str = "claude-sonnet-5-5"


def learned(action: str = "create", name: str = "demo-skill", instructions: str = "1. Do the thing.",
            lessons: list[str] | None = None, files: list[dict[str, str]] | None = None,
            description: str = "Use when doing the thing.") -> Response:
    """A response from the learning model, as structured output."""
    plan = {"skill": {"action": action, "name": name, "description": description,
                      "instructions": instructions, "files": files or []},
            "lessons": lessons or []}
    return Response([Text(json.dumps(plan))], "end_turn", model="claude-haiku-5-5")


class _Messages:
    def __init__(self, owner: "FakeClient", kind: str):
        self.owner, self.kind = owner, kind

    def create(self, **kwargs: Any) -> Response:
        self.owner.requests.append((self.kind, {**kwargs, "messages": [dict(m) for m in kwargs["messages"]]}))
        queue = self.owner.task_responses if self.kind == "task" else self.owner.learn_responses
        if not queue:
            raise AssertionError(f"FakeClient ran out of scripted {self.kind} responses")
        return queue.pop(0)


class FakeClient:
    """Task turns go through client.beta.messages; learning calls through client.messages."""

    def __init__(self, task: list[Response] | None = None, learn: list[Response] | None = None):
        self.task_responses = list(task or [])
        self.learn_responses = list(learn or [])
        self.requests: list[tuple[str, dict[str, Any]]] = []
        self.messages = _Messages(self, "learn")
        self.beta = type("Beta", (), {"messages": _Messages(self, "task")})()

    def task_requests(self) -> list[dict[str, Any]]:
        return [r for k, r in self.requests if k == "task"]
