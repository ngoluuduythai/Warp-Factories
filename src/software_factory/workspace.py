"""Isolated Git workspaces, observed verification, and explicit draft-PR publishing.

Commands are argv arrays, never interpolated shell strings. Worktrees isolate
Git changes; they are not an OS security sandbox for the commands a user chooses.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import time
from typing import Any
from urllib.parse import urlsplit
import uuid


class WorkspaceError(RuntimeError):
    """A workspace action could not safely complete; existing work is retained."""


@dataclass(frozen=True)
class Workspace:
    run_id: str
    repo: Path
    path: Path
    branch: str
    base_sha: str


_RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
_REMOTE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\Z")
_REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9_.-]*\Z")
_SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
_GIT_LOCATION_VARIABLES = {
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE",
    "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS",
}
_SHELLS = {"sh", "bash", "dash", "zsh", "ksh", "fish", "csh", "tcsh",
           "powershell", "pwsh", "cmd", "cmd.exe", "powershell.exe", "pwsh.exe"}


def _environment() -> dict[str, str]:
    env = dict(os.environ)
    for name in _GIT_LOCATION_VARIABLES:
        env.pop(name, None)
    for name in list(env):
        if name.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")):
            env.pop(name, None)
    env.update({"GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1"})
    return env


def _run(argv: list[str], cwd: Path, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    """Run a bounded administrative command. Also used as the publication seam."""
    try:
        return subprocess.run(
            argv, cwd=cwd, env=_environment(), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace", timeout=timeout, check=False,
        )
    except FileNotFoundError as error:
        raise WorkspaceError(f"Required executable is unavailable: {argv[0]}") from error
    except subprocess.TimeoutExpired as error:
        raise WorkspaceError(f"Command timed out: {argv[0]} (work was retained)") from error
    except OSError as error:
        raise WorkspaceError(f"Cannot run {argv[0]}: {error}") from error


def _checked(argv: list[str], cwd: Path, timeout: int = 60) -> str:
    result = _run(argv, cwd, timeout)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()[-4000:]
        raise WorkspaceError(f"{argv[0]} failed (exit {result.returncode}): {detail}")
    return result.stdout


def _git(path: Path, *args: str) -> str:
    return _checked(["git", "-C", str(path), *args], path)


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _repo_root(path: Path) -> Path:
    path = Path(path).expanduser().resolve()
    if not path.is_dir():
        raise WorkspaceError(f"Repository directory does not exist: {path}")
    return Path(_git(path, "rev-parse", "--show-toplevel").strip()).resolve()


def _common_git_dir(path: Path) -> Path:
    result = Path(_git(path, "rev-parse", "--git-common-dir").strip())
    return (result if result.is_absolute() else path / result).resolve()


def _validate_ref(ref: str) -> None:
    if (not isinstance(ref, str) or not ref or ref.startswith("-")
            or any(ord(char) < 32 for char in ref)):
        raise WorkspaceError("Git reference must be a nonempty ref, not an option or control text.")


def create_workspace(
    repo: Path, run_id: str, runs_dir: Path, base_ref: str = "HEAD",
) -> Workspace:
    """Create a new branch/worktree without stashing or changing source files.

    Dirty source files are deliberately preserved and not copied: the starting
    point is the explicitly resolved committed base_ref.
    """
    if not isinstance(run_id, str) or not _RUN_ID.fullmatch(run_id):
        raise WorkspaceError("Run ID must be 1–64 letters, digits, hyphens or underscores, starting with a letter/digit.")
    _validate_ref(base_ref)
    repo = _repo_root(repo)
    runs_dir = Path(runs_dir).expanduser().resolve()
    if _inside(runs_dir, repo):
        raise WorkspaceError("Run storage must be outside the source repository.")
    base_sha = _git(repo, "rev-parse", "--verify", "--end-of-options", f"{base_ref}^{{commit}}").strip()
    if not _SHA.fullmatch(base_sha):
        raise WorkspaceError("Git did not resolve the base to a complete commit SHA.")
    branch = f"factory/{run_id}"
    _git(repo, "check-ref-format", "--branch", branch)
    run_dir = runs_dir / run_id
    path = run_dir / "worktree"
    if run_dir.is_symlink() or path.is_symlink() or path.exists():
        raise WorkspaceError("Run worktree already exists or its location is a symlink.")
    if run_dir.exists() and not run_dir.is_dir():
        raise WorkspaceError("Run storage is not a directory.")
    run_dir.mkdir(parents=True, exist_ok=True)
    if run_dir.resolve() != run_dir or not _inside(path.resolve(), runs_dir):
        raise WorkspaceError("Run storage resolves outside its expected directory.")
    _git(repo, "worktree", "add", "-b", branch, str(path), base_sha)
    workspace = Workspace(run_id, repo, path, branch, base_sha)
    _assert_workspace(workspace)
    return workspace


def _assert_workspace(workspace: Workspace) -> None:
    if (not _RUN_ID.fullmatch(workspace.run_id)
            or workspace.branch != f"factory/{workspace.run_id}"
            or not _SHA.fullmatch(workspace.base_sha)):
        raise WorkspaceError("Workspace identity is invalid.")
    repo = Path(workspace.repo).resolve()
    path = Path(workspace.path)
    if path.is_symlink() or path.resolve() != path.absolute() or path.resolve() == repo:
        raise WorkspaceError("Workspace path no longer identifies its isolated worktree.")
    if _repo_root(path) != path.resolve() or _common_git_dir(path) != _common_git_dir(repo):
        raise WorkspaceError("Workspace is attached to an unexpected Git repository.")
    branch = _git(path, "symbolic-ref", "--quiet", "--short", "HEAD").strip()
    if branch != workspace.branch:
        raise WorkspaceError("Workspace branch changed; refusing to operate on another branch.")
    result = _run(["git", "-C", str(path), "merge-base", "--is-ancestor",
                   workspace.base_sha, "HEAD"], path)
    if result.returncode:
        raise WorkspaceError("Workspace HEAD no longer descends from its recorded base commit.")


def snapshot(workspace: Workspace) -> dict[str, Any]:
    """Return the real patch against the run's base, including untracked files."""
    _assert_workspace(workspace)
    path = workspace.path
    head = _git(path, "rev-parse", "--verify", "HEAD").strip()
    status = _git(path, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    diff = _git(path, "diff", "--no-ext-diff", "--no-textconv", "--binary", workspace.base_sha, "--")
    tracked = _git(path, "diff", "--name-only", "-z", workspace.base_sha, "--")
    untracked = _git(path, "ls-files", "--others", "--exclude-standard", "-z")
    changed = {name for name in tracked.split("\0") if name}
    for name in (name for name in untracked.split("\0") if name):
        # Git lists relative paths. Do not follow untracked symlinks: --no-index
        # represents their target text, not the contents of the target file.
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise WorkspaceError("Git returned an unsafe untracked file path.")
        result = _run(
            ["git", "-C", str(path), "diff", "--no-index", "--no-ext-diff",
             "--no-textconv", "--binary", "--", os.devnull, name],
            path,
        )
        if result.returncode not in (0, 1):
            raise WorkspaceError(f"Cannot inspect untracked file {name}: {result.stderr.strip()}")
        diff += result.stdout
        changed.add(name)
    if head != _git(path, "rev-parse", "--verify", "HEAD").strip():
        raise WorkspaceError("Workspace HEAD changed while its patch was being inspected.")
    return {"head_sha": head, "dirty": bool(status), "diff": diff,
            "changed_files": sorted(changed)}


def commit_changes(workspace: Workspace, message: str) -> str:
    """Commit this worktree with the user's configured Git identity; never invent one."""
    if not isinstance(message, str) or not message.strip() or "\0" in message:
        raise WorkspaceError("A nonempty commit message is required.")
    before = snapshot(workspace)
    if not before["dirty"]:
        return before["head_sha"]
    for identity in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        try:
            _git(workspace.path, "-c", "user.useConfigOnly=true", "var", identity)
        except WorkspaceError as error:
            raise WorkspaceError("Configure a real Git author and committer name/email before committing.") from error
    _git(workspace.path, "add", "--all", "--", ".")
    _git(workspace.path, "-c", "user.useConfigOnly=true", "commit", "-m", message)
    after = snapshot(workspace)
    if after["dirty"]:
        raise WorkspaceError("Commit left changes in the worktree; inspect them before verification.")
    return after["head_sha"]


def _validate_commands(commands: list[list[str]]) -> None:
    if not isinstance(commands, list) or not commands:
        raise WorkspaceError("At least one explicit verification command is required.")
    for argv in commands:
        if (not isinstance(argv, list) or not argv or
                any(not isinstance(arg, str) or "\0" in arg for arg in argv)
                or not argv[0].strip()):
            raise WorkspaceError("Each verification command must be a nonempty argv list of strings.")
        if Path(argv[0]).name.lower() in _SHELLS:
            raise WorkspaceError("Verification commands must invoke an executable directly, not a shell.")


def _stop_group(process: subprocess.Popen[Any]) -> None:
    """Terminate the whole POSIX command group, including orphaned grandchildren."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        process.wait()
        return
    try:
        process.wait(timeout=0.25)
    except subprocess.TimeoutExpired:
        pass
    # A parent may exit on TERM while a child ignores it. Always kill any
    # remaining group, not just when the parent is still alive.
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def verify(
    workspace: Workspace, commands: list[list[str]], timeout_seconds: int,
    output_dir: Path,
) -> list[dict[str, Any]]:
    """Run checks on a clean commit and invalidate success if that workspace changes.

    POSIX is required so a timeout can stop the entire process group. Logs are
    saved outside both worktrees. Ignored test/build products are allowed;
    tracked or untracked source changes invalidate verification.
    """
    _validate_commands(commands)
    if (isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds) or timeout_seconds <= 0):
        raise WorkspaceError("Verification timeout must be a positive number of seconds.")
    if os.name != "posix":
        raise WorkspaceError("Verification currently requires Linux or macOS process-group support.")
    baseline = snapshot(workspace)
    if baseline["dirty"]:
        raise WorkspaceError("Commit the worktree before verification; dirty files cannot verify an exact commit.")
    output_dir = Path(output_dir).expanduser().resolve()
    if _inside(output_dir, workspace.path.resolve()) or _inside(output_dir, workspace.repo.resolve()):
        raise WorkspaceError("Verification logs must be outside the source and isolated worktrees.")
    output_dir.mkdir(parents=True, exist_ok=True)
    invocation_id = uuid.uuid4().hex[:12]
    results: list[dict[str, Any]] = []
    for index, argv in enumerate(commands, 1):
        stdout_path = output_dir / f"check-{index:02d}-{invocation_id}.stdout.log"
        stderr_path = output_dir / f"check-{index:02d}-{invocation_id}.stderr.log"
        if stdout_path.is_symlink() or stderr_path.is_symlink():
            raise WorkspaceError("Verification log path must not be a symlink.")
        start = time.monotonic()
        status = "unavailable"
        exit_code: int | None = None
        with stdout_path.open("xb") as stdout, stderr_path.open("xb") as stderr:
            try:
                process = subprocess.Popen(
                    argv, cwd=workspace.path, env=_environment(),
                    stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                    start_new_session=True,
                )
            except OSError as error:
                stderr.write(f"Cannot launch command: {error}\n".encode("utf-8", errors="replace"))
            else:
                try:
                    exit_code = process.wait(timeout=timeout_seconds)
                    status = "passed" if exit_code == 0 else "failed"
                except subprocess.TimeoutExpired:
                    status = "timeout"
                    stderr.write(f"Command exceeded {timeout_seconds} seconds; terminating its process group.\n".encode())
                finally:
                    _stop_group(process)
        unchanged = False
        end_head: str | None = None
        detail: str | None = None
        try:
            after = snapshot(workspace)
            end_head = after["head_sha"]
            unchanged = (not after["dirty"] and end_head == baseline["head_sha"]
                         and after["diff"] == baseline["diff"])
        except WorkspaceError as error:
            detail = str(error)
        if not unchanged:
            status = "stale"
            detail = detail or "Workspace changed during verification; these results do not verify the proposed commit."
        result: dict[str, Any] = {
            "argv": list(argv), "exit_code": exit_code, "status": status,
            "stdout_path": str(stdout_path), "stderr_path": str(stderr_path),
            "duration_seconds": time.monotonic() - start,
            "head_sha": baseline["head_sha"], "end_head_sha": end_head,
            "workspace_unchanged": unchanged,
        }
        if detail:
            result["error"] = detail
        results.append(result)
        if not unchanged or status == "timeout":
            break
    return results


def _github_repository(url: str) -> str:
    """Accept only ordinary single-repository GitHub.com URLs, without credentials."""
    scp = re.fullmatch(r"git@github\.com:([^?#]+)", url, re.IGNORECASE)
    if scp:
        path = scp.group(1)
    else:
        parsed = urlsplit(url)
        try:
            port = parsed.port
        except ValueError as error:
            raise WorkspaceError("Publication remote has an invalid port.") from error
        if (parsed.scheme not in ("https", "ssh") or
                parsed.hostname is None or parsed.hostname.lower() != "github.com"
                or parsed.query or parsed.fragment or parsed.password
                or (parsed.scheme == "https" and parsed.username is not None)
                or (parsed.scheme == "ssh" and parsed.username not in (None, "git"))
                or port not in (None, 22, 443)):
            raise WorkspaceError("Publication requires a credential-free GitHub.com repository remote.")
        path = parsed.path.removeprefix("/")
    path = path.removesuffix(".git")
    if not _REPOSITORY.fullmatch(path):
        raise WorkspaceError("Publication remote does not identify one GitHub owner/repository.")
    return path


def _gh(cwd: Path, *args: str) -> str:
    return _checked(["gh", *args], cwd, timeout=120)


def _matching_prs(raw: str, branch: str, base_branch: str) -> list[dict[str, Any]]:
    try:
        rows = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as error:
        raise WorkspaceError("GitHub CLI returned invalid pull-request JSON.") from error
    if not isinstance(rows, list):
        raise WorkspaceError("GitHub CLI did not return a pull-request list.")
    matches = [row for row in rows if isinstance(row, dict)
               and row.get("headRefName") == branch
               and row.get("isCrossRepository") is False]
    for row in matches:
        if row.get("baseRefName") != base_branch:
            raise WorkspaceError("This work branch already targets a different PR base; inspect it before publishing.")
        if row.get("state") != "OPEN" or row.get("isDraft") is not True:
            raise WorkspaceError("This work branch already has a closed, merged, or non-draft PR; inspect it before publishing.")
    if len(matches) > 1:
        raise WorkspaceError("Multiple pull requests match this work branch; refusing to select one.")
    return matches


def _clean_head(workspace: Workspace, expected_head: str) -> None:
    current = snapshot(workspace)
    if current["dirty"] or current["head_sha"] != expected_head:
        raise WorkspaceError("Workspace changed after the recorded result; re-review and re-verify before publication.")


def publish_pull_request(
    workspace: Workspace, title: str, body: str, remote: str = "origin", *,
    expected_repository: str, base_branch: str = "main",
    expected_head_sha: str | None = None,
) -> dict[str, Any]:
    """Explicitly push the exact work commit and create/reuse one draft PR.

    This function never runs automatically, authenticates interactively, merges,
    force-pushes, or changes branch protection. The caller must require opt-in
    publication and pass its reviewed/verified expected_head_sha.
    """
    if (not isinstance(title, str) or not title.strip() or "\0" in title
            or not isinstance(body, str) or "\0" in body):
        raise WorkspaceError("Publication requires a title and a text body.")
    if not _REMOTE.fullmatch(remote) or not _REPOSITORY.fullmatch(expected_repository):
        raise WorkspaceError("Publication requires a safe remote name and explicit owner/repository.")
    _validate_ref(base_branch)
    _git(workspace.path, "check-ref-format", "--branch", base_branch)
    state = snapshot(workspace)
    head = expected_head_sha or state["head_sha"]
    if not _SHA.fullmatch(head):
        raise WorkspaceError("Publication requires a complete commit SHA.")
    _clean_head(workspace, head)
    if not state["changed_files"]:
        raise WorkspaceError("There is no change against the recorded base to publish.")
    urls = _git(workspace.path, "remote", "get-url", "--push", "--all", remote).splitlines()
    if len(urls) != 1 or _github_repository(urls[0]).lower() != expected_repository.lower():
        raise WorkspaceError("Push remote does not match the explicitly authorized GitHub repository.")
    repo_arg = f"github.com/{expected_repository}"
    _gh(workspace.path, "auth", "status", "--hostname", "github.com")
    fields = "url,headRefName,headRefOid,baseRefName,isDraft,state,isCrossRepository"
    existing = _matching_prs(
        _gh(workspace.path, "pr", "list", "--repo", repo_arg, "--head", workspace.branch,
            "--state", "all", "--limit", "100", "--json", fields),
        workspace.branch, base_branch,
    )
    expected_url = re.compile(r"https://github\.com/" + re.escape(expected_repository) + r"/pull/[0-9]+\Z", re.IGNORECASE)
    if existing and (not isinstance(existing[0].get("url"), str)
                     or not expected_url.fullmatch(existing[0]["url"])):
        raise WorkspaceError("Existing PR URL does not belong to the authorized repository.")
    body_path = workspace.path.parent / "pull-request-body.md"
    if body_path.is_symlink():
        raise WorkspaceError("Pull-request body path must not be a symlink.")
    body_path.write_text(body, encoding="utf-8")
    _clean_head(workspace, head)
    # Freeze the validated URL as well as the source SHA and destination ref.
    # Passing the remote name again would let a concurrent remote-config edit
    # retarget the push after preflight. Never use multiple push URLs.
    _checked(
        ["git", "-C", str(workspace.path), "-c", "push.followTags=false",
         "push", "--porcelain", "--no-force", "--no-follow-tags",
         "--recurse-submodules=no", urls[0], f"{head}:refs/heads/{workspace.branch}"],
        workspace.path, timeout=120,
    )
    _clean_head(workspace, head)
    if existing:
        url = existing[0].get("url", "")
        _gh(workspace.path, "pr", "edit", url, "--repo", repo_arg,
            "--title", title, "--body-file", str(body_path))
    else:
        url = _gh(workspace.path, "pr", "create", "--repo", repo_arg,
                  "--head", workspace.branch, "--base", base_branch, "--draft",
                  "--title", title, "--body-file", str(body_path)).strip()
    if not isinstance(url, str) or not expected_url.fullmatch(url):
        raise WorkspaceError("GitHub did not return a pull request in the authorized repository; inspect the pushed branch.")
    try:
        published = json.loads(_gh(workspace.path, "pr", "view", url,
                                   "--repo", repo_arg, "--json", fields))
    except json.JSONDecodeError as error:
        raise WorkspaceError("Could not verify the published pull request; inspect the pushed branch.") from error
    if (not isinstance(published, dict) or published.get("headRefOid") != head
            or published.get("headRefName") != workspace.branch
            or published.get("baseRefName") != base_branch
            or published.get("isDraft") is not True
            or published.get("isCrossRepository") is not False
            or published.get("state") != "OPEN"):
        raise WorkspaceError("Published PR does not match the recorded draft/head/base; inspect it before continuing.")
    _clean_head(workspace, head)
    return {"url": url, "head_sha": head, "branch": workspace.branch,
            "base_branch": base_branch, "reused": bool(existing)}
