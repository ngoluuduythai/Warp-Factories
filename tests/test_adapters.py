"""Adapter contract tests. All provider processes are mocked; no paid runs."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from software_factory.adapters import AgentError, AgentResult, run_agent


@unittest.skipUnless(os.name == "posix", "Adapters require POSIX process groups")
class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.cwd = self.root / "worktree"
        self.cwd.mkdir()
        self.output_dir = self.root / "artifacts"
        self.schema = {
            "type": "object", "properties": {"status": {"type": "string"}},
            "required": ["status"], "additionalProperties": False,
        }

    def invoke(self, provider="codex", **overrides):
        arguments = dict(
            provider=provider, role="reviewer", prompt="Inspect the proposed patch.",
            cwd=self.cwd, schema=self.schema, output_dir=self.output_dir,
            executable=sys.executable, timeout_seconds=20, read_only=True,
        )
        arguments.update(overrides)
        return run_agent(**arguments)

    def codex_process(self, response='{"status":"pass"}', stdout="", returncode=0):
        process = Mock(returncode=returncode, pid=54321)
        process.communicate.return_value = (stdout, "")
        def launch(command, **_kwargs):
            if response is not None:
                path = Path(command[command.index("--output-last-message") + 1])
                path.write_text(response, encoding="utf-8")
            return process
        return process, launch

    def only_invocation(self):
        return next(self.output_dir.iterdir())

    def test_codex_reader_uses_stdin_schema_and_read_only_sandbox(self):
        usage = {"input_tokens": 11, "output_tokens": 7, "cached_input_tokens": 3}
        process, launch = self.codex_process(stdout=json.dumps({"type": "turn.completed", "usage": usage}))
        with patch("software_factory.adapters.subprocess.Popen", side_effect=launch) as popen:
            result = self.invoke(model="configured-model")
        self.assertIsInstance(result, AgentResult)
        self.assertEqual(result.output, {"status": "pass"})
        self.assertEqual(result.usage, usage)
        command = popen.call_args.args[0]
        self.assertEqual(command[-1], "-")
        self.assertEqual(command[command.index("--sandbox") + 1], "read-only")
        self.assertEqual(command[command.index("--model") + 1], "configured-model")
        self.assertNotIn("Inspect the proposed patch.", command)
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", command)
        self.assertTrue(popen.call_args.kwargs["start_new_session"])
        self.assertFalse(popen.call_args.kwargs["shell"])
        self.assertEqual(popen.call_args.kwargs["cwd"], self.cwd)
        process.communicate.assert_called_once_with("Inspect the proposed patch.", timeout=20)
        self.assertEqual(json.loads((self.only_invocation() / "run.json").read_text())["status"], "completed")

    def test_codex_writer_uses_workspace_write_without_permission_bypass(self):
        _process, launch = self.codex_process()
        with patch("software_factory.adapters.subprocess.Popen", side_effect=launch):
            result = self.invoke(read_only=False, model=None)
        self.assertEqual(result.command[result.command.index("--sandbox") + 1], "workspace-write")
        self.assertNotIn("--model", result.command)
        self.assertNotIn("danger-full-access", result.command)
        self.assertEqual(result.usage, {})
        self.assertNotIn("total_cost_usd", result.usage)

    def test_claude_extracts_structured_output_and_observed_metrics(self):
        envelope = {
            "type": "result", "subtype": "success", "is_error": False,
            "structured_output": {"status": "pass"},
            "usage": {"input_tokens": 9, "output_tokens": 4, "unrelated": "ignore"},
            "total_cost_usd": 0.012, "num_turns": 2,
        }
        process = Mock(returncode=0)
        process.communicate.return_value = (json.dumps(envelope), "")
        with patch("software_factory.adapters.subprocess.Popen", return_value=process):
            result = self.invoke(provider="claude")
        self.assertEqual(result.output, envelope["structured_output"])
        self.assertEqual(result.usage, {"input_tokens": 9, "output_tokens": 4, "total_cost_usd": 0.012, "num_turns": 2})
        self.assertEqual(result.command[result.command.index("--tools") + 1], "Read,Glob,Grep")
        self.assertEqual(result.command[result.command.index("--permission-mode") + 1], "default")
        self.assertIn("mcp__*", result.command)
        self.assertIn("--strict-mcp-config", result.command)
        self.assertNotIn("--dangerously-skip-permissions", result.command)

    def test_claude_writer_uses_accept_edits_not_blanket_shell_approval(self):
        process = Mock(returncode=0)
        process.communicate.return_value = ('{"structured_output":{"status":"pass"}}', "")
        with patch("software_factory.adapters.subprocess.Popen", return_value=process):
            result = self.invoke(provider="claude", read_only=False)
        self.assertEqual(result.command[result.command.index("--permission-mode") + 1], "acceptEdits")
        self.assertNotIn("--allowedTools", result.command)
        self.assertNotIn("bypassPermissions", result.command)

    def test_claude_missing_structured_output_or_error_is_failure(self):
        envelopes = [
            {"result": '{"status":"pass"}'},
            {"structured_output": {"status": "pass"}, "is_error": True},
            {"structured_output": {"status": "pass"}, "subtype": "error_max_turns"},
            {"structured_output": []},
        ]
        for envelope in envelopes:
            with self.subTest(envelope=envelope):
                process = Mock(returncode=0)
                process.communicate.return_value = (json.dumps(envelope), "")
                with patch("software_factory.adapters.subprocess.Popen", return_value=process):
                    with self.assertRaises(AgentError):
                        self.invoke(provider="claude")

    def test_invalid_codex_output_is_rejected(self):
        for response in [None, "not json", "[]", "{}", '{"status":NaN}', '{"status":1e999}', '{"status":"pass","status":"fail"}']:
            with self.subTest(response=response):
                _process, launch = self.codex_process(response=response)
                with patch("software_factory.adapters.subprocess.Popen", side_effect=launch):
                    with self.assertRaises(AgentError):
                        self.invoke()

    def test_nonzero_exit_does_not_accept_a_valid_response_file(self):
        _process, launch = self.codex_process(returncode=1)
        with patch("software_factory.adapters.subprocess.Popen", side_effect=launch):
            with self.assertRaisesRegex(AgentError, "exited with code 1"):
                self.invoke()

    def test_each_call_has_fresh_process_and_response_path(self):
        _process, launch = self.codex_process()
        with patch("software_factory.adapters.subprocess.Popen", side_effect=launch) as popen:
            first = self.invoke()
            second = self.invoke()
        self.assertEqual(popen.call_count, 2)
        index = first.command.index("--output-last-message") + 1
        self.assertNotEqual(first.command[index], second.command[index])
        self.assertNotIn("resume", second.command)

    def test_timeout_kills_process_group_and_keeps_partial_logs(self):
        process, launch = self.codex_process(response=None)
        process.communicate.side_effect = [
            subprocess.TimeoutExpired(cmd="codex", timeout=20),
            ("partial stdout", "partial stderr"),
        ]
        with patch("software_factory.adapters.subprocess.Popen", side_effect=launch):
            with patch("software_factory.adapters.os.killpg") as killpg:
                with self.assertRaisesRegex(AgentError, "timed out"):
                    self.invoke()
        killpg.assert_called_once_with(54321, signal.SIGKILL)
        self.assertEqual(process.communicate.call_args.kwargs, {"timeout": 5})
        invocation = self.only_invocation()
        self.assertEqual((invocation / "stdout.log").read_text(), "partial stdout")
        self.assertEqual(json.loads((invocation / "run.json").read_text())["status"], "timed_out")

    def test_missing_cli_fails_without_starting_process(self):
        with patch("software_factory.adapters.shutil.which", return_value=None):
            with patch("software_factory.adapters.subprocess.Popen") as popen:
                with self.assertRaisesRegex(AgentError, "unavailable"):
                    self.invoke()
        popen.assert_not_called()

    def test_unexpected_communication_error_also_kills_process_group(self):
        process, launch = self.codex_process(response=None)
        process.poll.return_value = None
        process.communicate.side_effect = [OSError("pipe failure"), ("partial", "")]
        with patch("software_factory.adapters.subprocess.Popen", side_effect=launch):
            with patch("software_factory.adapters.os.killpg") as killpg:
                with self.assertRaises(AgentError):
                    self.invoke()
        killpg.assert_called_once_with(54321, signal.SIGKILL)

    def test_claude_credentials_in_structured_fields_are_redacted(self):
        process = Mock(returncode=0)
        process.communicate.return_value = (
            json.dumps({"structured_output": {"status": "pass", "Authorization": "Bearer never-print-this-token"}}),
            "",
        )
        with patch("software_factory.adapters.subprocess.Popen", return_value=process):
            result = self.invoke(provider="claude")
        self.assertEqual(result.output["Authorization"], "[REDACTED]")
        for path in self.only_invocation().iterdir():
            self.assertNotIn("never-print-this-token", path.read_text())

    def test_known_credentials_are_redacted_from_artifacts_and_result(self):
        secret = "sensitive-test-credential-48291"
        response = json.dumps({"status": secret})
        process, launch = self.codex_process(response=response)
        process.communicate.return_value = (f"Authorization: Bearer {secret}", f"api_key={secret}")
        with patch.dict(os.environ, {"TEST_API_KEY": secret}):
            with patch("software_factory.adapters.subprocess.Popen", side_effect=launch):
                result = self.invoke(prompt=f"Task context. password={secret}")
        self.assertNotIn(secret, result.raw_text)
        self.assertNotIn(secret, json.dumps(result.output))
        for path in self.only_invocation().iterdir():
            self.assertNotIn(secret, path.read_text())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_bad_parameters_are_rejected_before_process_creation(self):
        overrides = [
            {"provider": "mock"}, {"role": "../outside"}, {"timeout_seconds": 0},
            {"timeout_seconds": True}, {"prompt": ""}, {"schema": {}},
            {"model": "--dangerously-skip-permissions"}, {"read_only": "yes"},
            {"executable": "\x00invalid"},
        ]
        for arguments in overrides:
            with self.subTest(arguments=arguments):
                with patch("software_factory.adapters.subprocess.Popen") as popen:
                    with self.assertRaises(AgentError):
                        self.invoke(**arguments)
                popen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
