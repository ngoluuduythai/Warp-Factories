"""Real local Git/process tests; publication uses fakes and never reaches GitHub."""

from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from software_factory import workspace as module
from software_factory.workspace import (
    WorkspaceError, commit_changes, create_workspace, publish_pull_request,
    snapshot, verify,
)


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repo = self.root / "source"
        self.repo.mkdir()
        self.env = dict(os.environ)
        self.env["GIT_CONFIG_GLOBAL"] = os.devnull
        self.env["GIT_CONFIG_NOSYSTEM"] = "1"
        for name in list(self.env):
            if name.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_")):
                self.env.pop(name, None)
        self.environment_patch = patch.dict(os.environ, self.env, clear=True)
        self.environment_patch.start()
        self.addCleanup(self.environment_patch.stop)
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Factory Tests")
        self.git("config", "user.email", "factory-tests@example.invalid")
        (self.repo / "tracked.txt").write_text("baseline\n")
        (self.repo / ".gitignore").write_text("__pycache__/\n*.pyc\n")
        self.git("add", ".")
        self.git("commit", "-m", "Initial fixture")
        self.base = self.git("rev-parse", "HEAD").strip()
        self.runs = self.root / "runs"
        self.logs = self.root / "logs"

    def git(self, *args, path=None):
        result = subprocess.run(
            ["git", "-C", str(path or self.repo), *args],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, check=True,
        )
        return result.stdout

    def create(self, run_id="test-run"):
        return create_workspace(self.repo, run_id, self.runs)

    def changed_commit(self, run_id="test-run"):
        work = self.create(run_id)
        (work.path / "tracked.txt").write_text("implemented\n")
        return work, commit_changes(work, "Implement fixture")

    def test_isolates_committed_base_and_preserves_dirty_source(self):
        (self.repo / "tracked.txt").write_text("user's unfinished work\n")
        (self.repo / "private-note.txt").write_text("untracked source\n")
        work = self.create()
        self.assertEqual(work.base_sha, self.base)
        self.assertEqual((work.path / "tracked.txt").read_text(), "baseline\n")
        self.assertFalse((work.path / "private-note.txt").exists())
        (work.path / "tracked.txt").write_text("factory edit\n")
        self.assertEqual((self.repo / "tracked.txt").read_text(), "user's unfinished work\n")
        self.assertEqual(self.git("branch", "--show-current").strip(), "main")
        self.assertEqual(self.git("branch", "--show-current", path=work.path).strip(), "factory/test-run")

    def test_rejects_run_id_injection_ref_option_and_storage_escape(self):
        for value in ("../outside", "-option", "x/y", "run..id", "x;touch pwned", "x\nnext"):
            with self.subTest(value=value), self.assertRaises(WorkspaceError):
                create_workspace(self.repo, value, self.runs)
        with self.assertRaises(WorkspaceError):
            create_workspace(self.repo, "valid", self.runs, "--help")
        with self.assertRaises(WorkspaceError):
            create_workspace(self.repo, "valid", self.repo / ".factory-runs")
        self.runs.mkdir()
        outside = self.root / "outside"
        outside.mkdir()
        (self.runs / "linked").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(WorkspaceError):
            create_workspace(self.repo, "linked", self.runs)
        self.assertFalse((outside / "worktree").exists())

    def test_existing_run_is_not_overwritten(self):
        work = self.create()
        (work.path / "local.txt").write_text("preserve me")
        with self.assertRaises(WorkspaceError):
            self.create()
        self.assertEqual((work.path / "local.txt").read_text(), "preserve me")

    def test_snapshot_includes_tracked_untracked_and_symlink_without_following(self):
        work = self.create()
        (work.path / "tracked.txt").write_text("updated\n")
        (work.path / "new file.txt").write_text("new content\n")
        secret = self.root / "outside-secret"
        secret.write_text("SECRET-CONTENTS-MUST-NOT-BE-FOLLOWED")
        (work.path / "link").symlink_to(secret)
        state = snapshot(work)
        self.assertTrue(state["dirty"])
        self.assertEqual(state["changed_files"], ["link", "new file.txt", "tracked.txt"])
        self.assertIn("+updated", state["diff"])
        self.assertIn("+new content", state["diff"])
        self.assertIn("new file mode 120000", state["diff"])
        self.assertNotIn("SECRET-CONTENTS-MUST-NOT-BE-FOLLOWED", state["diff"])
        head = commit_changes(work, "Commit scoped changes")
        self.assertNotEqual(head, self.base)
        self.assertFalse(snapshot(work)["dirty"])
        self.assertIn("+updated", snapshot(work)["diff"])
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), self.base)
        self.assertEqual(commit_changes(work, "No changes"), head)

    def test_identity_is_not_invented(self):
        work = self.create()
        (work.path / "tracked.txt").write_text("pending\n")
        self.git("config", "--unset", "user.name")
        self.git("config", "--unset", "user.email")
        with self.assertRaisesRegex(WorkspaceError, "Configure a real Git"):
            commit_changes(work, "Should not commit")
        self.assertEqual(snapshot(work)["head_sha"], self.base)

    def test_rejects_switched_branch_or_foreign_workspace(self):
        work = self.create()
        self.git("switch", "-c", "unrelated", path=work.path)
        with self.assertRaisesRegex(WorkspaceError, "branch changed"):
            commit_changes(work, "Cannot write unrelated branch")
        with self.assertRaises(WorkspaceError):
            snapshot(replace(work, path=self.repo))

    def test_real_verification_records_success_failure_and_unavailable(self):
        work, head = self.changed_commit()
        commands = [
            [sys.executable, "-c", "print('observed pass')"],
            [sys.executable, "-c", "import sys; print('observed failure', file=sys.stderr); sys.exit(7)"],
            ["/nonexistent/software-factory-test-command"],
        ]
        results = verify(work, commands, 5, self.logs)
        self.assertEqual([row["status"] for row in results], ["passed", "failed", "unavailable"])
        self.assertEqual([row["exit_code"] for row in results], [0, 7, None])
        self.assertTrue(all(row["head_sha"] == head and row["workspace_unchanged"] for row in results))
        self.assertIn("observed pass", Path(results[0]["stdout_path"]).read_text())
        self.assertIn("observed failure", Path(results[1]["stderr_path"]).read_text())
        second = verify(work, [commands[0]], 5, self.logs)
        self.assertNotEqual(results[0]["stdout_path"], second[0]["stdout_path"])
        self.assertTrue(Path(results[0]["stdout_path"]).exists())

    def test_empty_shell_dirty_and_invalid_timeout_cannot_report_pass(self):
        work = self.create()
        invalid = ([], [["sh", "-c", "true"]], [["bash", "-lc", "true"]], [[""]], ["echo ok"])
        for commands in invalid:
            with self.subTest(commands=commands), self.assertRaises(WorkspaceError):
                verify(work, commands, 5, self.logs)
        for timeout in (0, -1, True, float("nan"), float("inf")):
            with self.subTest(timeout=timeout), self.assertRaises(WorkspaceError):
                verify(work, [[sys.executable, "-c", "pass"]], timeout, self.logs)
        with self.assertRaises(WorkspaceError):
            verify(work, [[sys.executable, "-c", "pass"]], 5, work.path / "logs")
        (work.path / "tracked.txt").write_text("uncommitted\n")
        with self.assertRaisesRegex(WorkspaceError, "Commit the worktree"):
            verify(work, [[sys.executable, "-c", "pass"]], 5, self.logs)

    def test_zero_exit_with_source_mutation_is_stale(self):
        work, _ = self.changed_commit()
        command = [sys.executable, "-c", "from pathlib import Path; Path('tracked.txt').write_text('changed during test')"]
        result = verify(work, [command], 5, self.logs)[0]
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["status"], "stale")
        self.assertFalse(result["workspace_unchanged"])

    def test_head_change_during_verification_is_stale(self):
        work, head = self.changed_commit()
        command = [sys.executable, "-c",
                   "import subprocess; subprocess.run(['git','commit','--allow-empty','-m','unexpected'], check=True)"]
        result = verify(work, [command], 5, self.logs)[0]
        self.assertEqual(result["status"], "stale")
        self.assertEqual(result["head_sha"], head)
        self.assertNotEqual(result["end_head_sha"], head)

    @unittest.skipUnless(os.name == "posix", "Process-group verification uses POSIX")
    def test_timeout_terminates_descendants_even_if_they_ignore_term(self):
        work = self.create()
        marker = self.root / "escaped-child.txt"
        child = (
            "import signal,time; from pathlib import Path; "
            "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
            f"time.sleep(2); Path({str(marker)!r}).write_text('survived')"
        )
        parent = "import subprocess,sys,time; subprocess.Popen([sys.executable,'-c'," + repr(child) + "]); time.sleep(30)"
        result = verify(work, [[sys.executable, "-c", parent]], 0.3, self.logs)[0]
        self.assertEqual(result["status"], "timeout")
        self.assertIsNone(result["exit_code"])
        self.assertTrue(result["workspace_unchanged"])
        time.sleep(2)
        self.assertFalse(marker.exists(), "A timed-out command left a live child process.")

    def _publishing_fixture(self, existing=False, modify_during_lookup=False,
                            malformed_url=False, retarget_during_lookup=False):
        work, head = self.changed_commit()
        self.git("remote", "add", "origin", "https://github.com/example/project.git")
        url = "https://github.com/example/project/pull/42"
        row = {"url": url, "headRefName": work.branch, "headRefOid": head,
               "baseRefName": "main", "isDraft": True, "state": "OPEN",
               "isCrossRepository": False}
        real_run = module._run
        calls = []

        def fake_run(argv, cwd, timeout=60):
            calls.append(list(argv))
            if argv[0] == "gh":
                action = argv[1:3]
                if action == ["auth", "status"]:
                    output = ""
                elif action == ["pr", "list"]:
                    if modify_during_lookup:
                        (work.path / "tracked.txt").write_text("changed while reading GitHub\n")
                    if retarget_during_lookup:
                        self.git("remote", "set-url", "origin", "https://github.com/other/repository.git")
                    listing = dict(row)
                    if malformed_url:
                        listing["url"] = "https://github.com/other/repository/pull/9"
                    output = json.dumps([listing] if existing else [])
                elif action == ["pr", "create"]:
                    output = url + "\n"
                elif action == ["pr", "edit"]:
                    output = url + "\n"
                elif action == ["pr", "view"]:
                    output = json.dumps(row)
                else:
                    raise AssertionError(f"Unexpected external action: {argv}")
                return subprocess.CompletedProcess(argv, 0, output, "")
            if argv[0] == "git" and "push" in argv:
                return subprocess.CompletedProcess(argv, 0, "pushed fixture\n", "")
            return real_run(argv, cwd, timeout)

        return work, head, url, calls, fake_run

    def test_opt_in_publication_pushes_exact_sha_and_creates_draft_with_body_file(self):
        work, head, url, calls, fake_run = self._publishing_fixture()
        body = "Why this changes\n\nLiteral $(touch should-not-exist) and dollar signs\n"
        with patch.object(module, "_run", side_effect=fake_run):
            result = publish_pull_request(work, "Fixture change", body,
                                          expected_repository="example/project",
                                          expected_head_sha=head)
        self.assertEqual(result["url"], url)
        self.assertEqual(result["head_sha"], head)
        self.assertFalse(result["reused"])
        pushes = [argv for argv in calls if argv[0] == "git" and "push" in argv]
        self.assertEqual(len(pushes), 1)
        self.assertEqual(pushes[0][-1], f"{head}:refs/heads/{work.branch}")
        self.assertEqual(pushes[0][-2], "https://github.com/example/project.git")
        self.assertIn("--no-force", pushes[0])
        create = next(argv for argv in calls if argv[:3] == ["gh", "pr", "create"])
        self.assertIn("--draft", create)
        body_path = Path(create[create.index("--body-file") + 1])
        self.assertEqual(body_path.read_text(), body)
        self.assertFalse((work.path / "should-not-exist").exists())

    def test_reuses_existing_draft_pr_without_creating_another(self):
        work, head, url, calls, fake_run = self._publishing_fixture(existing=True)
        with patch.object(module, "_run", side_effect=fake_run):
            result = publish_pull_request(work, "Updated", "New observed checks",
                                          expected_repository="example/project", expected_head_sha=head)
        self.assertTrue(result["reused"])
        self.assertEqual(result["url"], url)
        self.assertFalse(any(argv[:3] == ["gh", "pr", "create"] for argv in calls))
        self.assertTrue(any(argv[:3] == ["gh", "pr", "edit"] for argv in calls))

    def test_mismatched_destination_or_head_is_rejected_before_external_calls(self):
        work, head, _, calls, fake_run = self._publishing_fixture()
        with patch.object(module, "_run", side_effect=fake_run):
            with self.assertRaisesRegex(WorkspaceError, "does not match"):
                publish_pull_request(work, "No", "No", expected_repository="other/project", expected_head_sha=head)
            with self.assertRaisesRegex(WorkspaceError, "changed"):
                publish_pull_request(work, "No", "No", expected_repository="example/project",
                                     expected_head_sha=work.base_sha)
        self.assertFalse(any(argv[0] == "gh" or "push" in argv for argv in calls))

    def test_stale_head_or_wrong_pr_url_during_lookup_prevents_push(self):
        work, head, _, calls, fake_run = self._publishing_fixture(existing=True, modify_during_lookup=True)
        with patch.object(module, "_run", side_effect=fake_run):
            with self.assertRaises(WorkspaceError):
                publish_pull_request(work, "No", "No", expected_repository="example/project",
                                     expected_head_sha=head)
        self.assertFalse(any(argv[0] == "git" and "push" in argv for argv in calls))

    def test_wrong_pr_url_prevents_push_or_edit(self):
        work, head, _, calls, fake_run = self._publishing_fixture(existing=True, malformed_url=True)
        with patch.object(module, "_run", side_effect=fake_run):
            with self.assertRaisesRegex(WorkspaceError, "URL"):
                publish_pull_request(work, "No", "No", expected_repository="example/project",
                                     expected_head_sha=head)
        self.assertFalse(any(argv[0] == "git" and "push" in argv for argv in calls))
        self.assertFalse(any(argv[:3] == ["gh", "pr", "edit"] for argv in calls))

    def test_remote_config_change_cannot_retarget_the_preflighted_push(self):
        work, head, _, calls, fake_run = self._publishing_fixture(retarget_during_lookup=True)
        with patch.object(module, "_run", side_effect=fake_run):
            publish_pull_request(work, "Fixture", "Verified local change",
                                 expected_repository="example/project", expected_head_sha=head)
        push = next(argv for argv in calls if argv[0] == "git" and "push" in argv)
        self.assertEqual(push[-2], "https://github.com/example/project.git")


if __name__ == "__main__":
    unittest.main()
