"""Validated local task/config data; issue text is never executable input."""
from __future__ import annotations

import json
import re
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


class FactoryError(Exception):
    """An actionable configuration or workflow error."""


def commands(value: Any) -> list[list[str]]:
    if not isinstance(value, list) or not value:
        raise FactoryError("At least one explicit verification argv command is required.")
    for argv in value:
        if (not isinstance(argv, list) or not argv or
                any(not isinstance(arg, str) or not arg or "\x00" in arg for arg in argv)):
            raise FactoryError("Verification commands must be nonempty arrays of argument strings.")
    return value


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    description: str
    acceptance_criteria: list[str]
    verification: list[list[str]]
    allowed_paths: list[str] = field(default_factory=list)
    requires_plan_approval: bool = False
    source_url: str | None = None

    @classmethod
    def from_dict(cls, data: dict, fallback_commands: list[list[str]] | None = None) -> "Task":
        if not isinstance(data, dict):
            raise FactoryError("Task must be a JSON object.")
        unknown = set(data) - set(cls.__dataclass_fields__)
        if unknown:
            raise FactoryError(f"Unknown task fields: {', '.join(sorted(unknown))}")
        for key in ("id", "title", "description"):
            if not isinstance(data.get(key), str) or not data[key].strip():
                raise FactoryError(f"Task {key} must be a nonempty string.")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", data["id"]):
            raise FactoryError("Task id must be an alphanumeric slug of at most 80 characters.")
        criteria = data.get("acceptance_criteria")
        if not isinstance(criteria, list) or not criteria or any(not isinstance(x, str) or not x.strip() for x in criteria):
            raise FactoryError("Task requires nonempty acceptance_criteria.")
        allowed = data.get("allowed_paths", [])
        if not isinstance(allowed, list) or any(
            not isinstance(p, str) or not p or p.startswith(("/", "-")) or
            ".." in Path(p).parts or "\\" in p or ".git" in Path(p).parts for p in allowed
        ):
            raise FactoryError("allowed_paths must be safe repository-relative paths/globs.")
        approval = data.get("requires_plan_approval", False)
        if not isinstance(approval, bool):
            raise FactoryError("requires_plan_approval must be true or false.")
        source = data.get("source_url")
        if source is not None and not isinstance(source, str):
            raise FactoryError("source_url must be a string or null.")
        return cls(data["id"], data["title"], data["description"], criteria,
                   commands(data.get("verification") or fallback_commands), allowed, approval, source)

    @classmethod
    def load(cls, path: Path, fallback_commands: list[list[str]] | None = None) -> "Task":
        try:
            return cls.from_dict(json.loads(path.read_text()), fallback_commands)
        except (OSError, json.JSONDecodeError) as exc:
            raise FactoryError(f"Cannot read task: {exc}") from exc


@dataclass(frozen=True)
class Config:
    provider: str = "codex"
    model: str | None = None
    executable: str | None = None
    max_repairs: int = 2
    max_agent_calls: int = 12
    agent_timeout_seconds: int = 900
    check_timeout_seconds: int = 300
    verification: list[list[str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.provider not in {"codex", "claude"}:
            raise FactoryError("provider must be codex or claude.")
        for key, lo, hi in (("max_repairs", 0, 5), ("max_agent_calls", 1, 50),
                            ("agent_timeout_seconds", 1, 7200), ("check_timeout_seconds", 1, 7200)):
            value = getattr(self, key)
            if type(value) is not int or not lo <= value <= hi:
                raise FactoryError(f"{key} must be an integer in [{lo}, {hi}].")
        for key in ("model", "executable"):
            value = getattr(self, key)
            if value is not None and (not isinstance(value, str) or not value or "\x00" in value):
                raise FactoryError(f"{key} must be a nonempty string or omitted.")
        if self.verification:
            commands(self.verification)

    @classmethod
    def load(cls, path: Path | None) -> "Config":
        if path is None:
            return cls()
        try:
            raw = tomllib.loads(path.read_text())
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise FactoryError(f"Cannot read config: {exc}") from exc
        if set(raw) - {"agents", "workflow", "verification"}:
            raise FactoryError("Config supports [agents], [workflow], [verification] only.")
        data: dict = {}
        for section, keys in (("agents", {"provider", "model", "executable"}),
                              ("workflow", {"max_repairs", "max_agent_calls", "agent_timeout_seconds", "check_timeout_seconds"})):
            values = raw.get(section, {})
            if not isinstance(values, dict) or set(values) - keys:
                raise FactoryError(f"Unsupported settings in [{section}].")
            data.update(values)
        verify = raw.get("verification", {})
        if not isinstance(verify, dict) or set(verify) - {"commands"}:
            raise FactoryError("[verification] supports commands only.")
        if "commands" in verify:
            data["verification"] = commands(verify["commands"])
        return cls(**data)

    def to_dict(self) -> dict:
        return asdict(self)
