"""Atomic local state and process locks for resumable task runs."""
from __future__ import annotations
import fcntl
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from .models import FactoryError


def save(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or path.parent.is_symlink():
        raise FactoryError("Refusing a symlink for run state.")
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def load(path: Path) -> dict:
    if path.is_symlink():
        raise FactoryError("Refusing a symlink for run state.")
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
            value = json.load(stream)
    except (OSError, json.JSONDecodeError) as exc:
        raise FactoryError(f"Cannot read run state {path}: {exc}") from exc
    if not isinstance(value, dict) or value.get("schema_version") != 1:
        raise FactoryError("Unsupported or invalid run state.")
    return value


@contextmanager
def locked(run_dir: Path):
    if run_dir.is_symlink():
        raise FactoryError("Refusing a symlink for a run directory.")
    run_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock_path = run_dir / ".lock"
    if lock_path.is_symlink():
        raise FactoryError("Refusing a symlink for a run lock.")
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_APPEND | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    except OSError as exc:
        raise FactoryError(f"Cannot acquire run lock: {exc}") from exc
    with os.fdopen(fd, "a+") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise FactoryError("This run is already active in another process.") from exc
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)
