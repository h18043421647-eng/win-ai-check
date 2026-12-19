"""Offline regression tests. No system tools or API accounts are needed."""
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import check


class Checks(unittest.TestCase):
    def test_missing(self):
        self.assertIn("未找到", check.discover(lambda _: None)["git"])

    def test_alias(self):
        self.assertIn("别名", check.discover(lambda _: r"C:\WindowsApps\python.exe")["python"])

    def test_privacy(self):
        self.assertNotIn("private", str(check.discover(lambda _: "private/bin")))

    def test_response(self):
        factory = Mock()
        factory.return_value.getresponse.return_value.status = 401
        self.assertIn("HTTP 401", check.probe("example.invalid", factory))
        factory.return_value.request.assert_called_once_with("GET", "/v1/models")
        factory.return_value.close.assert_called_once()

    def test_timeout(self):
        self.assertIn("超时", check.probe("example.invalid", Mock(side_effect=TimeoutError)))

    def test_response_statuses(self):
        for status, state in [(200, "http"), (401, "http"), (403, "review"),
                              (429, "review"), (502, "review")]:
            with self.subTest(status=status):
                factory = Mock()
                factory.return_value.getresponse.return_value.status = status
                row = check.network_result("example.invalid", factory)
                self.assertEqual((row.version, row.state), (f"HTTP {status}", state))

    def test_error_explanations_and_cleanup(self):
        for error, hint in [(ssl.SSLError(), "TLS"), (socket.gaierror(), "DNS"),
                            (OSError("private"), "网络")]:
            with self.subTest(error=error):
                factory = Mock()
                factory.return_value.request.side_effect = error
                row = check.network_result("example.invalid", factory)
                self.assertEqual(row.state, "error")
                self.assertIn(hint, row.advice)
                self.assertNotIn("private", row.advice)
                factory.return_value.close.assert_called_once()

    def test_default_scan_does_not_execute_or_connect(self):
        with patch("check.read_version") as read, patch("check.network_result") as request:
            rows = check.scan(which=lambda name: name + ".exe")
        self.assertEqual([r.key for r in rows if r.key in check.TOOLS], list(check.TOOLS))
        self.assertEqual([r.state for r in rows if r.key in ("smi", "cuda", "nvcc")], ["skip"] * 3)
        read.assert_not_called()
        request.assert_not_called()

    def test_explicit_network_checks_only_two_hosts(self):
        with patch("check.network_result", side_effect=lambda host: host) as request:
            rows = check.scan(network=True, which=lambda _: None)
        self.assertEqual(rows[-2:], list(check.HOSTS))
        self.assertEqual(request.call_count, 2)

    def test_missing_optional_tools_not_errors(self):
        rows = check.scan(which=lambda k: k if k in check.BASIC else None)
        self.assertEqual([r.state for r in rows if r.key in check.TOOLS], ["found"] * 4 + ["optional"] * 4)

    def test_unpaired_node_npm(self):
        node_only = check.discover(lambda k: k if k == "node" else None)
        self.assertIn("组件", node_only["npm"])
        npm_only = check.discover(lambda k: k if k == "npm" else None)
        self.assertIn("待确认", npm_only["npm"])

    def test_search_path_and_order(self):
        with TemporaryDirectory(prefix="示例 空格") as folder:
            exe = Path(folder) / ("node.exe" if os.name == "nt" else "node")
            exe.touch(mode=0o755)
            self.assertEqual(check.find_command("node", f'"{folder}"'), str(exe))
            self.assertIsNone(check.find_command("node", "."))
            self.assertIsNone(check.find_command("node", ""))

    def test_versions_and_limited_environment(self):
        for sample, expected in [
            ("v22.19.0", "22.19.0"), ("git version 2.50.0.windows.1", "2.50.0"),
            ("Python 3.12.8", "3.12.8"), ("codex-cli 0.75.0", "0.75.0"),
            ("2.0.7 (Claude Code)", "2.0.7"), ("10.9.2", "10.9.2"),
            ("warning\n0.12.1", "0.12.1"), ("private token 1.2.3", ""),
        ]:
            with self.subTest(sample=sample), patch.dict(os.environ, {"OPENAI_API_KEY": "secret"}):
                with patch("check.subprocess.run", return_value=Mock(
                        returncode=0, stdout=sample.encode())) as run:
                    self.assertEqual(check.read_version("git", "git.exe"), expected)
                    args, kwargs = run.call_args
                    self.assertEqual(args[0], ["git.exe", "--version"])
                    self.assertNotIn("OPENAI_API_KEY", kwargs["env"])
                    self.assertFalse(kwargs.get("shell", False))
                    self.assertGreater(kwargs["timeout"], 0)

    def test_timeout_does_not_leak_output(self):
        error = subprocess.TimeoutExpired("private", 5, output=b"secret")
        with patch("check.subprocess.run", side_effect=error):
            result = check.inspect_tool("git", {"git": "git.exe"}, True)
        self.assertEqual(result.state, "review")
        self.assertNotIn("secret", result.summary())

    def test_windows_shims_read_metadata_only(self):
        with TemporaryDirectory() as folder, patch("check.subprocess.run") as run:
            package = Path(folder) / "node_modules" / "@openai" / "codex" / "package.json"
            package.parent.mkdir(parents=True)
            for ext in ("cmd", "bat", "ps1"):
                path = str(Path(folder) / ("codex." + ext))
                package.write_text('{"name":"@openai/codex","version":"0.2.1"}', encoding="utf8")
                self.assertEqual(check.read_version("codex", path), "0.2.1")
                for bad in ("{}", "oops", '["name"]', '{"name":"other","version":"1.2"}'):
                    package.write_text(bad, encoding="utf8")
                    self.assertEqual(check.read_version("codex", path), "")
            run.assert_not_called()

    def test_report_private_and_exclusive(self):
        rows = check.scan(which=lambda k: f"/private/{k}")
        with TemporaryDirectory() as folder:
            file = Path(folder) / "report.json"
            check.save_report(file, rows)
            first = file.read_text("utf8")
            self.assertNotIn("private", first)
            self.assertIn("已找到", json.loads(first)["git"])
            with self.assertRaises(FileExistsError):
                check.save_report(file, [])
            self.assertEqual(first, file.read_text("utf8"))
