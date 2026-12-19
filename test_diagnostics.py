"""Deterministic device, DSH and API fixtures, including systems without NVIDIA."""
import ctypes
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import check
import hardware
import harness


class DeepSeekTests(TestCase):
    def test_windows_bundled(self):
        path = os.path.join("EXAMPLE", "resources", "runtime", "cli", "bin", "dsh.cmd")
        self.assertTrue(harness.bundled(path))
        with patch("check.run_tool") as run:
            desktop, cli, engine = check.dsh_rows(path, check.Finding("node", "missing", ""), True, "0.2.0")
        self.assertEqual([desktop.state, cli.state, engine.state], ["found", "found", "optional"])
        run.assert_not_called()

    def test_desktop_without_cli_is_valid(self):
        desktop, cli, engine = check.dsh_rows(None, None, True, "")
        self.assertEqual([desktop.state, cli.state, engine.state], ["found", "optional", "optional"])

    def test_npm_version_rule(self):
        with TemporaryDirectory() as folder:
            metadata = Path(folder) / "node_modules" / "@deepseek-ai" / "dsh" / "package.json"
            metadata.parent.mkdir(parents=True)
            metadata.write_text(json.dumps({"name": "@deepseek-ai/dsh", "version": "0.3.0-rc.4",
                                            "engines": {"node": "^24.22.3 || >=26.13.1"}}), encoding="utf8")
            path = str(Path(folder) / "dsh.cmd")
            node = check.Finding("node", "found", "", "22.19.0")
            with patch("check.run_tool") as run:
                _, cli, engine = check.dsh_rows(path, node, True, None)
                self.assertEqual(cli.version, "0.3.0-rc.4")
                self.assertEqual(engine.state, "review")
                self.assertNotIn(folder, engine.summary())
                self.assertEqual(check.dsh_rows(path, None, False, None)[2].state, "skip")
                run.assert_not_called()

    def test_unreadable_range_does_not_claim_compatibility(self):
        node = check.Finding("node", "found", "", "24.22.3")
        with patch("check.package_info", return_value={"engines": {"node": "private"}}):
            row = check.dsh_rows("dsh.cmd", node, True, None)[2]
        self.assertEqual(row.state, "unknown")
        self.assertNotIn("private", row.summary())

    def test_ranges(self):
        cases = [
            ("^24.22.3 || >=26.13.1", "24.22.2", False),
            ("^24.22.3 || >=26.13.1", "24.22.3", True),
            ("^24.22.3 || >=26.13.1", "25.0.0", False),
            ("^24.22.3 || >=26.13.1", "26.13.1", True),
            (">=22.19.0 <23.0.0", "22.19.0", True),
            ("^0.2.1", "0.3.0", False),
            ("~22.1.0", "22.1.1", None),
            ("*", "22.0.0", None),
            (None, "22.0.0", None),
            (">=22.0.0", "22.0.0-rc.1", None),
        ]
        for spec, version, expected in cases:
            with self.subTest(spec=spec, version=version):
                self.assertIs(harness.node_range(spec, version), expected)


class DeviceTests(TestCase):
    def test_reading_memory(self):
        self.assertEqual(ctypes.sizeof(hardware._MemoryStatus), 64)
        if sys.platform == "win32":
            total, available = hardware.memory()
            self.assertGreater(total, 0)
            self.assertTrue(0 <= available <= total)

    def test_multiple_cards(self):
        result = hardware.parse_cards("NVIDIA GeForce RTX 4060, 8192, 6144, 576.12\n"
                                      "Tesla T4, 16384, 4096, 576.12\n"
                                      "not a device, N/A, N/A, error\n")
        self.assertEqual(len(result), 2)
        self.assertEqual((result[0].total, result[0].free), (8, 6))
        self.assertEqual(result[1].driver, "576.12")

    def test_bad_memory_is_unknown(self):
        result = hardware.parse_cards("private/path, 4096, 4097, secret\nTesla T4, 1024, N/A, 1.2")
        self.assertEqual([c.free for c in result], [None, None])
        self.assertNotIn("private", str(result))
        self.assertNotIn("secret", str(result))

    def test_capacity(self):
        self.assertLess(hardware.required(7, "Q4"), hardware.required(7, "Q8"))
        self.assertLess(hardware.required(7, "Q8"), hardware.required(7, "FP16"))
        self.assertAlmostEqual(hardware.required(7, "Q4"), 5.54, places=2)
        self.assertEqual(hardware.largest(9.2), 8)
        self.assertEqual(hardware.largest(0), 0)
        self.assertIsNone(hardware.largest(None))

    @patch("hardware.driver_cuda", return_value="12.5")
    def test_toolkit_is_not_driver_version(self, driver):
        def fake(path, *args):
            if path == "nvcc":
                return "Cuda compilation tools, release 13.0, V13.0.1"
            return "NVIDIA RTX 4090, 24576, 12288, 576.12"
        with patch("check.run_tool", side_effect=fake):
            rows = check.hardware_rows(True, lambda name: name)
        self.assertEqual(rows[1].free_gib, 12)
        self.assertEqual(rows[2].version, "12.5")
        self.assertEqual(rows[3].version, "13.0")
        self.assertEqual(rows[3].state, "review")

    @patch("hardware.driver_cuda", return_value="")
    def test_no_gpu(self, driver):
        rows = check.hardware_rows(True, lambda name: None)
        self.assertTrue(all(r.state == "optional" for r in rows[1:]))

    def test_offline_no_tools_launched(self):
        with patch("check.run_tool") as run, patch("hardware.driver_cuda") as cuda:
            check.scan(which=lambda key: key + ".exe")
            run.assert_not_called()
            cuda.assert_not_called()

    def test_no_shell(self):
        with patch("check.subprocess.run") as proc:
            for ext in ("bat", "cmd", "ps1"):
                self.assertEqual(check.run_tool("nvidia-smi." + ext, "--version"), "")
            proc.assert_not_called()

    def test_latency_includes_headers(self):
        factory = Mock()
        factory.return_value.getresponse.return_value.status = 401
        with patch("check.perf_counter", side_effect=[1, 1.083]):
            row = check.network_result(check.HOSTS[1], factory)
        self.assertEqual(row.state, "http")
        self.assertEqual(row.latency_ms, 83)
        self.assertIn("83 ms", row.summary())

    def test_node_prerelease_not_stable(self):
        with patch("check.run_tool", return_value="v24.22.3-rc.1"):
            self.assertEqual(check.read_version("node", "node.exe"), "")

    def test_current_python_version(self):
        if Path(sys.executable).is_absolute():
            self.assertEqual(check.read_version("python", sys.executable), sys.version.split()[0])
