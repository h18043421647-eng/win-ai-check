"""Run these on Windows or in a Linux graphical session."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

import check
import gui


def example(versions=False, network=False, gpu=False):
    paths = {k: k if k in check.BASIC and k != "git" else None for k in check.TOOLS}
    rows = [check.inspect_tool(k, paths, False) for k in check.DEVELOPMENT]
    rows.extend(check.dsh_rows(None, rows[0], versions, "0.2.1"))
    rows.append(check.Finding("ram", "ok", "内存测试", "16 GiB", 10))
    if network:
        rows.extend(check.Finding(h, "http", "模拟响应", "HTTP 401") for h in check.HOSTS)
    return rows


class Summary(unittest.TestCase):
    def test_attention_excludes_optional(self):
        self.assertEqual(gui.overview(example()), (3, 1, 3))


@unittest.skipUnless(sys.platform == "win32" or os.environ.get("DISPLAY"), "需要图形桌面")
class Desktop(unittest.TestCase):
    def setUp(self):
        self.root = gui.tk.Tk()
        self.addCleanup(self.root.destroy)
        self.errors = []
        self.root.report_callback_exception = lambda *exc: self.errors.append(exc)
        self.app = gui.App(self.root)
        self.root.update()

    def wait_for_scan(self):
        deadline = time.monotonic() + 5
        while self.app.busy and time.monotonic() < deadline and not self.errors:
            self.root.update()
            time.sleep(.01)
        self.assertFalse(self.errors)
        self.assertFalse(self.app.busy)

    def test_scan_select_repeat_export(self):
        app = self.app
        self.assertEqual(str(app.export_btn["state"]), "disabled")
        with patch("gui.scan", side_effect=example) as scan:
            app.start_btn.invoke()
            app.start()  # Ignore double clicks.
            self.wait_for_scan()
            scan.assert_called_once_with(False, False, gpu=False)
            self.assertEqual(app.selected, 3)
            self.assertEqual(app.command["text"], "git --version")
            self.assertTrue(app.complete)
            app.network.set(True)
            app.start()
            self.wait_for_scan()
            app.switch(3)
            self.assertEqual(len(app.items()), 2)
            app.choose(1)
            self.assertFalse(app.terminal.winfo_manager())
            app.switch(0)
            app.choose(0)
            self.assertEqual(app.command["text"], "node --version")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "demo.json"
            with patch("gui.filedialog.asksaveasfilename", return_value=str(path)):
                app.export()
                data = json.loads(path.read_text(encoding="utf-8"))
                self.assertIn("HTTP 401", data[check.HOSTS[0]])
                with patch("gui.messagebox.showwarning") as warning:
                    app.export()
                    warning.assert_called_once()
        with patch("gui.filedialog.asksaveasfilename", return_value=""), patch("gui.save_report") as save:
            app.export()
            save.assert_not_called()

    def test_failure_enables_retry(self):
        with patch("gui.scan", side_effect=OSError("private details")):
            self.app.start()
            self.wait_for_scan()
        self.assertFalse(self.app.complete)
        self.assertEqual(str(self.app.start_btn["state"]), "normal")
        self.assertEqual(str(self.app.export_btn["state"]), "disabled")
        self.assertNotIn("private", self.app.summary["text"])

    def test_dark_mode_and_calculator(self):
        app = self.app
        app.versions.set(True)
        app.gpu.set(True)
        app.switch(2)
        app.size.set(5)
        app.estimate(precision="Q8")
        with patch("gui.scan", side_effect=example):
            app.start()
            self.wait_for_scan()
        app.toggle()
        self.root.update()
        self.assertEqual(app.page, 2)
        self.assertTrue(app.complete and app.dark and app.versions.get() and app.gpu.get())
        self.assertEqual(app.precision, "Q8")
        self.assertEqual(app.params["text"], "32B")
        self.assertTrue(app.calculator.winfo_ismapped())
        app.switch(1)
        self.assertEqual(app.name["text"], "DSH Desktop")
        app.switch(3)
        self.assertTrue(all(row.state == "skip" for row in app.items()))
        self.assertFalse(self.errors)
