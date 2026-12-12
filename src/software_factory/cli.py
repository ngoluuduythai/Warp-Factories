"""Local command line interface. Only explicit run/benchmark commands use agents."""

from __future__ import annotations

import argparse
from dataclasses import asdict, replace
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid

from .adapters import AgentError
from .evaluation import aggregate_runs, compare_benchmarks, score_run
from .models import Config, FactoryError, Task, commands
from .store import load, save
from .workspace import WorkspaceError


_REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9_.-]*\Z")
_SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
_ACTIONABLE = (FactoryError, WorkspaceError, AgentError)


# Lazy forwarding keeps read-only commands independent of runner initialization.
# It also provides a narrow test seam without a fake provider in production.
def run_task(*args, **kwargs):
    from .runner import run_task as run
    return run(*args, **kwargs)


def resume_run(*args, **kwargs):
    from .runner import resume_run as resume
    return resume(*args, **kwargs)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise FactoryError(message)


def _path(value: str | Path) -> Path:
    return Path(value).expanduser().resolve()


def _default_runs() -> Path:
    return Path.home() / ".local" / "state" / "software-factory" / "runs"


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="software-factory", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def execution(command, *, benchmark=False):
        command.add_argument("--repo", required=True, type=Path)
        command.add_argument("--task", required=True, type=Path, action="append" if benchmark else "store")
        command.add_argument("--config", type=Path)
        command.add_argument("--model")
        command.add_argument("--runs-dir", type=Path, default=_default_runs())
        command.add_argument("--base-ref", default="HEAD")

    run = sub.add_parser("run", help="Run one explicit task in an isolated worktree")
    execution(run)
    run.add_argument("--provider", choices=("codex", "claude"))
    run.add_argument("--publish", action="store_true", help="Push and open a draft PR only after passing verification")
    run.add_argument("--github-repo", metavar="OWNER/REPO")
    run.add_argument("--base-branch", default="main")

    resume = sub.add_parser("resume", help="Resume existing state without resetting its budgets")
    resume.add_argument("run_dir", type=Path)
    resume.add_argument("--approve-plan", metavar="EXACT_HASH")

    for name, help_text in (("status", "Read persisted run state"), ("report", "Score recorded run evidence")):
        command = sub.add_parser(name, help=help_text)
        command.add_argument("run_dir", type=Path)

    metrics = sub.add_parser("metrics", help="Aggregate recorded runs without starting agents")
    metrics.add_argument("--runs-dir", type=Path, default=_default_runs())

    compare = sub.add_parser("compare", help="Compare matched task runs at identical base commits")
    compare.add_argument("baseline", type=Path)
    compare.add_argument("candidate", type=Path)

    doctor = sub.add_parser("doctor", help="Report local executable availability; no authentication or network checks")
    doctor.add_argument("--provider", choices=("codex", "claude"))

    benchmark = sub.add_parser("benchmark", help="Run real task/provider trials at one pinned base; never publish")
    execution(benchmark, benchmark=True)
    benchmark.add_argument("--providers", nargs="+", required=True, choices=("codex", "claude"))

    issue = sub.add_parser("import-issue", help="Read a GitHub issue into a task with user-supplied checks")
    issue.add_argument("number", type=int)
    issue.add_argument("--github-repo", required=True, metavar="OWNER/REPO")
    issue.add_argument("--acceptance", required=True, action="append", metavar="TEXT")
    verify = issue.add_mutually_exclusive_group(required=True)
    verify.add_argument("--config", type=Path)
    verify.add_argument("--verification", metavar="JSON", help='Explicit argv arrays, e.g. [["python","-m","unittest"]]')
    issue.add_argument("--allowed-path", action="append", default=[])
    issue.add_argument("--requires-plan-approval", action="store_true")
    issue.add_argument("--output", required=True, type=Path)
    return parser


def _config(arguments) -> Config:
    config = Config.load(_path(arguments.config) if arguments.config else None)
    overrides = {}
    if getattr(arguments, "provider", None) is not None:
        overrides["provider"] = arguments.provider
    if arguments.model is not None:
        overrides["model"] = arguments.model
    return replace(config, **overrides)


def _repository(value: str | None, *, required=False) -> None:
    if value is None and not required:
        return
    if not isinstance(value, str) or not _REPOSITORY.fullmatch(value):
        raise FactoryError("--github-repo must be an explicit OWNER/REPO (required with --publish).")


def _ref(value: str) -> None:
    if not value or value.startswith("-") or any(ord(char) < 32 for char in value):
        raise FactoryError("Git references must be nonempty names, not options or control text.")


def _exit_for_run(record: dict) -> int:
    status = record.get("status")
    if status == "completed":
        return 0
    if status == "failed":
        return 1
    return 2


def _emit(value) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))


def _read_json(path: Path):
    try:
        return json.loads(_path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise FactoryError(f"Cannot read JSON file: {path}") from error


def _run_records(path: Path) -> list[dict]:
    value = _read_json(path)
    if isinstance(value, dict):
        value = value.get("runs")
    if not isinstance(value, list) or not all(isinstance(record, dict) for record in value):
        raise FactoryError("Comparison inputs must be arrays of raw run records or objects with a runs array.")
    return value


def _metrics(runs_dir: Path) -> tuple[dict, int]:
    runs_dir = _path(runs_dir)
    if runs_dir.exists() and not runs_dir.is_dir():
        raise FactoryError("Run storage is not a directory.")
    records, invalid = [], []
    # Never descend into task worktrees or per-agent artifact run.json files.
    for path in sorted(runs_dir.glob("*/run.json")):
        try:
            records.append(load(path))
        except FactoryError as error:
            invalid.append({"path": str(path), "error": str(error)})
    result = aggregate_runs(records)
    result["invalid_runs"] = invalid
    return result, 2 if invalid else 0


def _doctor(provider: str | None) -> tuple[dict, int]:
    tools = {}
    for name in ("git", "codex", "claude", "gh"):
        location = shutil.which(name)
        tools[name] = {"available": location is not None, "path": location}
    agent_available = tools[provider]["available"] if provider else any(tools[name]["available"] for name in ("codex", "claude"))
    ready = tools["git"]["available"] and agent_available and os.name == "posix"
    return {
        "status": "available" if ready else "unavailable", "provider": provider,
        "python_version": sys.version.split()[0], "posix_supported": os.name == "posix",
        "tools": tools, "authentication": "not_checked", "live_execution": "not_checked",
        "note": "Executable presence does not establish authentication, supported flags, model access, or successful execution. gh is needed only for explicit publication/import.",
    }, 0 if ready else 2


def _local_git(repo: Path, *arguments: str) -> str:
    env = dict(os.environ)
    for name in list(env):
        if name in {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS"} or name.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")):
            env.pop(name)
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *arguments], cwd=repo, env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise FactoryError("Cannot inspect the local Git repository.") from error
    if result.returncode:
        raise FactoryError("Git could not resolve the requested repository/base commit.")
    return result.stdout.strip()


def _resolve_base(repo: Path, ref: str) -> tuple[Path, str]:
    _ref(ref)
    repo = _path(repo)
    root = _path(_local_git(repo, "rev-parse", "--show-toplevel"))
    sha = _local_git(root, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")
    if not _SHA.fullmatch(sha):
        raise FactoryError("The benchmark base did not resolve to a complete commit SHA.")
    return root, sha


def _benchmark(arguments) -> tuple[dict, int]:
    config = _config(arguments)
    tasks = [Task.load(_path(path), config.verification) for path in arguments.task]
    if len({task.id for task in tasks}) != len(tasks):
        raise FactoryError("Benchmark task IDs must be unique.")
    providers = arguments.providers
    if len(set(providers)) != len(providers):
        raise FactoryError("Benchmark providers must be unique; compare separate batches for model changes.")
    if len(providers) > 1 and config.executable is not None:
        raise FactoryError("A custom executable cannot be shared across multiple benchmark providers; use separate configs/batches.")
    repo, base_sha = _resolve_base(arguments.repo, arguments.base_ref)
    runs_dir = _path(arguments.runs_dir)
    if runs_dir.is_relative_to(repo):
        raise FactoryError("Benchmark storage must be outside the source repository.")
    batch_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    batch_dir = runs_dir / "benchmarks" / batch_id
    report_path = batch_dir / "report.json"
    report = {
        "schema_version": 1, "kind": "benchmark", "benchmark_id": batch_id,
        "status": "running", "repo": str(repo), "base_sha": base_sha,
        "report_path": str(report_path), "configuration_files": {}, "runs": [],
        "configurations": [], "errors": [],
    }
    configs = {provider: replace(config, provider=provider) for provider in providers}
    for provider, selected in configs.items():
        report["configurations"].append({"provider": provider, "config": selected.to_dict(),
                                         "model_selection": selected.model if selected.model else "CLI default (not pinned)"})
        report["configuration_files"][provider] = str(batch_dir / f"{provider}.json")
    save(report_path, report)

    results = {provider: [] for provider in providers}
    for provider, selected in configs.items():
        for task in tasks:
            try:
                record = run_task(task, repo, runs_dir, selected, base_ref=base_sha, publish=False)
            except _ACTIONABLE as error:
                report["errors"].append({"provider": provider, "task_id": task.id, "error": str(error)})
                save(report_path, report)
                continue
            except Exception:
                report["status"] = "failed"
                report["errors"].append({"provider": provider, "task_id": task.id, "error": "Unexpected runner failure; inspect retained run artifacts."})
                save(report_path, report)
                raise
            results[provider].append(record)
            report["runs"].append(record)
            save(batch_dir / f"{provider}.json", {"runs": results[provider]})
            save(report_path, report)

    report["summaries"] = {provider: aggregate_runs(records) for provider, records in results.items()}
    codes = [_exit_for_run(record) for record in report["runs"]]
    code = 1 if 1 in codes else 2 if 2 in codes or report["errors"] else 0
    report["status"] = "completed" if code == 0 else "failed" if code == 1 else "blocked"
    for provider, records in results.items():
        save(batch_dir / f"{provider}.json", {"runs": records})
    save(report_path, report)
    return report, code


def _import_issue(arguments) -> dict:
    _repository(arguments.github_repo, required=True)
    if arguments.number <= 0:
        raise FactoryError("Issue number must be positive.")
    if any(not item.strip() for item in arguments.acceptance):
        raise FactoryError("Acceptance criteria must not be empty.")
    if arguments.config:
        verification = commands(Config.load(_path(arguments.config)).verification)
    else:
        try:
            verification = commands(json.loads(arguments.verification))
        except json.JSONDecodeError as error:
            raise FactoryError("--verification must be JSON arrays of explicit argv commands.") from error
    output = _path(arguments.output)
    if output.exists():
        raise FactoryError("Output already exists; choose a new task path.")
    if shutil.which("gh") is None:
        raise FactoryError("gh is unavailable; install and authenticate it to read the issue.")
    env = dict(os.environ)
    env["GH_PROMPT_DISABLED"] = "1"
    try:
        result = subprocess.run(
            ["gh", "issue", "view", str(arguments.number), "--repo", arguments.github_repo,
             "--json", "number,title,body,url"],
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise FactoryError("Could not read the issue through gh.") from error
    if result.returncode:
        raise FactoryError("gh could not read the issue; check its repository access and authentication.")
    try:
        issue = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise FactoryError("gh returned invalid issue JSON.") from error
    if not isinstance(issue, dict) or issue.get("number") != arguments.number:
        raise FactoryError("gh returned an unexpected issue.")
    title = issue.get("title")
    body = issue.get("body") or f"Implement the issue described by this title: {title}"
    task = Task.from_dict({
        "id": f"issue-{arguments.number}", "title": title, "description": body,
        "acceptance_criteria": arguments.acceptance, "verification": verification,
        "allowed_paths": arguments.allowed_path,
        "requires_plan_approval": arguments.requires_plan_approval,
        "source_url": issue.get("url"),
    })
    save(output, asdict(task))
    return {"status": "imported", "output": str(output), "task": asdict(task),
            "note": "Issue text was imported as task data. Verification commands came only from your explicit input/config. No agent run was started."}


def main(argv=None) -> int:
    try:
        arguments = _parser().parse_args(argv)
        command = arguments.command
        if command == "run":
            config = _config(arguments)
            task = Task.load(_path(arguments.task), config.verification)
            _repository(arguments.github_repo, required=arguments.publish)
            _ref(arguments.base_ref)
            _ref(arguments.base_branch)
            record = run_task(
                task, _path(arguments.repo), _path(arguments.runs_dir), config,
                base_ref=arguments.base_ref, publish=arguments.publish,
                expected_repository=arguments.github_repo, base_branch=arguments.base_branch,
            )
            _emit(record)
            return _exit_for_run(record)
        if command == "resume":
            record = resume_run(_path(arguments.run_dir), approve_plan=arguments.approve_plan)
            _emit(record)
            return _exit_for_run(record)
        if command in {"status", "report"}:
            record = load(_path(arguments.run_dir) / "run.json")
            _emit(record if command == "status" else score_run(record))
            return 0
        if command == "metrics":
            result, code = _metrics(arguments.runs_dir)
        elif command == "compare":
            result = compare_benchmarks(_run_records(arguments.baseline), _run_records(arguments.candidate))
            code = 0
        elif command == "doctor":
            result, code = _doctor(arguments.provider)
        elif command == "benchmark":
            result, code = _benchmark(arguments)
        else:
            result, code = _import_issue(arguments), 0
        _emit(result)
        return code
    except SystemExit as error:
        return int(error.code or 0)
    except (*_ACTIONABLE, ValueError) as error:
        _emit({"status": "error", "message": str(error)})
        return 2
    except Exception as error:
        _emit({"status": "failed", "message": f"Unexpected {type(error).__name__}; inspect retained run artifacts."})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
