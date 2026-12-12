"""Process adapters for installed coding CLIs; no model SDK or hosted factory.

Codex flags were checked with ``codex --help`` and ``codex exec --help``.
Claude flags/output follow https://code.claude.com/docs/en/cli-reference and
https://code.claude.com/docs/en/headless (checked 2026-12-12).

Every call starts a fresh POSIX process group. CLI permissions are preserved:
Codex uses its read-only/workspace-write sandbox; Claude uses restricted tools
for readers and acceptEdits for writers, never permission bypass. Claude readers
cannot run shell checks, so the host supplies diffs and runs verification.
These controls are not a complete OS/network isolation boundary. Installed
CLI configuration, hooks, authentication and administrator policy still apply.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time
from typing import Any


class AgentError(RuntimeError):
    """A provider could not return a usable structured result."""


@dataclass(frozen=True)
class AgentResult:
    output: dict
    raw_text: str
    duration_seconds: float
    usage: dict
    command: list[str]


_ROLE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
_SECRET_ENV = re.compile(r"TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|CREDENTIAL", re.I)
_AUTH_HEADER = re.compile(
    r"(?i)(\b(?:authorization|proxy-authorization)[\"']?\s*[:=]\s*[\"']?)"
    r"(?:bearer|basic)\s+[^\s,;\"']+"
)
_KEY_ASSIGNMENT = re.compile(
    r"(?i)(\b(?:api[_-]?key|access[_-]?token|refresh[_-]?token|password|secret)"
    r"\s*[\"']?\s*[:=]\s*[\"']?)([^\s,;\"'}]+)"
)
_SECRET_KEY = re.compile(
    r"(?:authorization|proxy-authorization|cookie|set-cookie|x-api-key|"
    r"api[_-]?key|access[_-]?token|refresh[_-]?token|token|password|secret)\Z", re.I
)
_USAGE_KEYS = frozenset({
    "input_tokens", "output_tokens", "cached_input_tokens", "total_tokens",
    "cache_creation_input_tokens", "cache_read_input_tokens",
    "total_cost_usd", "num_turns", "duration_ms", "duration_api_ms",
})


def _redactor():
    # Read only values with credential-shaped names, solely to remove them from
    # artifacts. Never serialize or print the environment or its keys.
    secrets = sorted(
        {value for key, value in os.environ.items()
         if _SECRET_ENV.search(key) and len(value) >= 8},
        key=len, reverse=True,
    )

    def redact(text: str) -> str:
        for secret in secrets:
            text = text.replace(secret, "[REDACTED]")
        text = _AUTH_HEADER.sub(r"\1[REDACTED]", text)
        return _KEY_ASSIGNMENT.sub(r"\1[REDACTED]", text)

    return redact


def _scrub(value: Any, redact) -> Any:
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [_scrub(item, redact) for item in value]
    if isinstance(value, dict):
        return {
            redact(str(key)): "[REDACTED]" if _SECRET_KEY.fullmatch(str(key)) else _scrub(item, redact)
            for key, item in value.items()
        }
    return value


def _write_private(path: Path, content: str) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(content)


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def _load_json(text: str) -> Any:
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON object key")
            result[key] = value
        return result

    def invalid_constant(_value):
        raise ValueError("Non-finite JSON number")

    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Non-finite JSON number")
        return number

    return json.loads(
        text, object_pairs_hook=pairs, parse_constant=invalid_constant,
        parse_float=finite_float,
    )


def _object_output(value: Any, schema: dict) -> dict:
    # The CLI applies the supplied schema. This guard additionally rejects a
    # missing object or required top-level fields; it is not a general validator.
    if not isinstance(value, dict):
        raise AgentError("Provider output is not a JSON object")
    required = schema.get("required", [])
    if isinstance(required, list) and any(key not in value for key in required):
        raise AgentError("Provider output is missing a required top-level field")
    return value


def _metrics(value: Any) -> dict:
    if not isinstance(value, dict):
        return {}
    return {
        key: item for key, item in value.items()
        if key in _USAGE_KEYS and isinstance(item, (int, float))
        and not isinstance(item, bool) and item >= 0
    }


def _codex_usage(stdout: str) -> dict:
    usage = {}
    for line in stdout.splitlines():
        try:
            event = _load_json(line)
        except (ValueError, TypeError):
            continue
        if isinstance(event, dict) and event.get("type") == "turn.completed":
            usage = _metrics(event.get("usage"))
    return usage


def _kill_group(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _after_kill(process: subprocess.Popen) -> tuple[str, str]:
    """Drain without hanging if a detached descendant retained an output pipe."""
    try:
        return process.communicate(timeout=5)
    except subprocess.TimeoutExpired as error:
        for stream in (process.stdout, process.stderr):
            if stream is not None:
                stream.close()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        def decode(value):
            return value.decode("utf-8", "replace") if isinstance(value, bytes) else (value or "")
        return decode(error.output), decode(error.stderr)


def run_agent(
    *, provider: str, role: str, prompt: str, cwd: Path, schema: dict,
    output_dir: Path, model: str | None = None, timeout_seconds: int = 900,
    executable: str | None = None, read_only: bool = False,
) -> AgentResult:
    """Run a fresh CLI invocation and retain private, redacted artifacts.

    Each invocation writes under ``output_dir/<role>-<unique>/``: prompt,
    response schema, stdout/stderr, structured response and run metadata.
    No credentials or environment dump are intentionally logged. Redaction is
    best effort; prompts and inspected source remain potentially private data.

    ``usage`` contains only metrics actually emitted by the CLI. In particular,
    a missing cost is absent, never zero; Claude's reported ``total_cost_usd``
    is its estimate, not a reconciled bill. No authentication or capability is
    inferred merely because an executable exists.
    """
    if provider not in {"codex", "claude"}:
        raise AgentError("Provider must be 'codex' or 'claude'")
    if os.name != "posix":
        raise AgentError("CLI adapters require POSIX process groups (Linux or macOS)")
    if not isinstance(role, str) or not _ROLE.fullmatch(role):
        raise AgentError("Role must be a simple alphanumeric name")
    if not isinstance(prompt, str) or not prompt.strip():
        raise AgentError("A non-empty prompt is required")
    if not isinstance(schema, dict) or not schema:
        raise AgentError("A non-empty JSON Schema object is required")
    if type(timeout_seconds) is not int or timeout_seconds <= 0:
        raise AgentError("timeout_seconds must be a positive integer")
    if type(read_only) is not bool:
        raise AgentError("read_only must be a boolean")
    if executable is not None and (
        not isinstance(executable, str) or not executable or "\x00" in executable
    ):
        raise AgentError("executable must name a CLI executable")
    if model is not None and (
        not isinstance(model, str) or not model.strip()
        or model.startswith("-") or "\x00" in model
    ):
        raise AgentError("Model must be a non-empty model identifier")
    try:
        cwd = Path(cwd).resolve(strict=True)
        if not cwd.is_dir():
            raise OSError("Working directory is not a directory")
        schema_text = _json_text(schema)
    except (OSError, ValueError, TypeError) as error:
        raise AgentError("Working directory or response schema is invalid") from error
    program = shutil.which(executable or provider)
    if program is None:
        raise AgentError(f"{provider} CLI executable is unavailable; install and authenticate it first")

    redact = _redactor()
    try:
        output_dir = Path(output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        invocation = Path(tempfile.mkdtemp(prefix=f"{role}-", dir=output_dir))
        schema_path = invocation / "schema.json"
        response_path = invocation / "response.json"
        _write_private(invocation / "prompt.txt", redact(prompt))
        _write_private(schema_path, schema_text)
    except OSError as error:
        raise AgentError("Cannot create private agent artifacts") from error

    if provider == "codex":
        command = [
            program, "--ask-for-approval", "never", "exec", "--ephemeral",
            "--sandbox", "read-only" if read_only else "workspace-write",
            "--color", "never", "--json", "--output-schema", str(schema_path),
            "--output-last-message", str(response_path),
        ]
        if model is not None:
            command.extend(["--model", model])
        command.append("-")
    else:
        command = [
            program, "--print", "--output-format", "json",
            "--json-schema", schema_text,
            "--no-session-persistence", "--permission-prompts", "none",
            "--permission-mode", "default" if read_only else "acceptEdits",
            "--tools", "Read,Glob,Grep" if read_only else "Read,Glob,Grep,Edit,Write,Bash",
            "--disallowedTools", "mcp__*", "--strict-mcp-config",
            "--mcp-config", '{"mcpServers":{}}',
        ]
        if model is not None:
            command.extend(["--model", model])

    metadata = {
        "provider": provider, "role": role, "read_only": read_only,
        "command": [redact(argument) for argument in command],
        "status": "starting", "timeout_seconds": timeout_seconds,
    }
    started = time.monotonic()
    stdout = stderr = ""
    process = None
    try:
        process = subprocess.Popen(
            command, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
            start_new_session=True, shell=False,
        )
        try:
            stdout, stderr = process.communicate(prompt, timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            _kill_group(process)
            stdout, stderr = _after_kill(process)
            metadata["status"] = "timed_out"
            raise AgentError(f"{provider} {role} timed out; artifacts: {invocation}") from None

        metadata["returncode"] = process.returncode
        if process.returncode != 0:
            raise AgentError(f"{provider} {role} exited with code {process.returncode}; artifacts: {invocation}")

        if provider == "codex":
            try:
                if response_path.is_symlink():
                    raise AgentError("Final structured response must not be a symbolic link")
                raw_text = response_path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as error:
                raise AgentError("Codex returned no readable final structured response") from error
            output = _object_output(_load_json(raw_text), schema)
            usage = _codex_usage(stdout)
        else:
            envelope = _load_json(stdout)
            if not isinstance(envelope, dict):
                raise AgentError("Claude returned an invalid result envelope")
            if envelope.get("is_error") or str(envelope.get("subtype", "")).startswith("error"):
                raise AgentError(f"Claude reported a failed run; artifacts: {invocation}")
            if "structured_output" not in envelope:
                raise AgentError("Claude returned no structured_output; a text result is insufficient")
            output = _object_output(envelope["structured_output"], schema)
            raw_text = _json_text(output)
            usage = _metrics(envelope.get("usage"))
            usage.update(_metrics(envelope))

        output = _scrub(output, redact)
        raw_text = redact(raw_text)
        _write_private(response_path, _json_text(output))
        metadata["status"] = "completed"
        metadata["usage"] = usage
        return AgentResult(
            output=output, raw_text=raw_text,
            duration_seconds=time.monotonic() - started,
            usage=usage, command=metadata["command"],
        )
    except AgentError:
        if metadata["status"] != "timed_out":
            metadata["status"] = "failed"
        raise
    except (OSError, ValueError, TypeError) as error:
        metadata["status"] = "failed"
        if process is not None and process.poll() is None:
            _kill_group(process)
            stdout, stderr = _after_kill(process)
        raise AgentError(f"{provider} could not produce valid structured output; artifacts: {invocation}") from error
    except BaseException:
        metadata["status"] = "interrupted"
        if process is not None:
            _kill_group(process)
            stdout, stderr = _after_kill(process)
        raise
    finally:
        metadata["duration_seconds"] = time.monotonic() - started
        # Even malformed or partial final output must not remain unsanitized.
        try:
            if response_path.is_file() and not response_path.is_symlink():
                _write_private(response_path, redact(response_path.read_text(encoding="utf-8", errors="replace")))
            _write_private(invocation / "stdout.log", redact(stdout))
            _write_private(invocation / "stderr.log", redact(stderr))
            _write_private(invocation / "run.json", _json_text(metadata))
        except (OSError, ValueError) as error:
            raise AgentError(f"Cannot persist private agent artifacts: {invocation}") from error
