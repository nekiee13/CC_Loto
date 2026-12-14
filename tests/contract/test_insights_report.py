import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from unittest.mock import patch


def _browser_worker(command, timeout):
    """Run in a dedicated interpreter so descendants belong only to this fixture."""
    import ctypes

    if sys.platform == "win32":
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        kernel.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
        job = kernel.CreateJobObjectW(None, None)
        if not job or not kernel.AssignProcessToJobObject(job, wintypes.HANDLE(-1)):
            raise ctypes.WinError(ctypes.get_last_error())
        # A browser can exit after starting a separate process. The kernel job
        # owns both, even if the original browser PID has already disappeared.
        status = 1
        try:
            status = subprocess.run(command, stdout=sys.stdout, stderr=sys.stderr,
                                    timeout=timeout).returncode
        finally:
            if not kernel.TerminateJobObject(job, status):
                raise ctypes.WinError(ctypes.get_last_error())
        return status

    # On Linux adopt orphaned descendants, including detached crash handlers.
    # Read this worker's children only. Reaping one generation reveals the next.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:  # PR_SET_CHILD_SUBREAPER
        raise OSError(ctypes.get_errno(), "Cannot isolate browser descendants")
    children = Path("/proc/thread-self/children")
    children.read_text()  # Fail before launching if /proc is unavailable.
    try:
        return subprocess.run(command, timeout=timeout).returncode
    finally:
        while pids := children.read_text().split():
            for pid in map(int, pids):
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.waitpid(pid, 0)


if __name__ == "__main__" and sys.argv[1:2] == ["--browser-worker"]:
    sys.exit(_browser_worker(sys.argv[3:], float(sys.argv[2])))

import pandas as pd
import plotly.graph_objects as go

from dynamix import insights_report as report, viz


ROOT = Path(__file__).resolve().parents[2]


def run_browser_command(command, cwd, timeout=60):
    return subprocess.run([sys.executable, "-I", "-S", str(Path(__file__).resolve()),
                           "--browser-worker", str(timeout), *command],
                          cwd=cwd, capture_output=True)


def saved(directory, name, amount, generated_at=None):
    path = directory / name
    data = {"opt_run_id": name, "scoreboard": {"beam": {"net_eur": amount}}}
    if generated_at:
        data["generated_at"] = generated_at
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def synthetic(evidence):
    amounts = [0.0, None, evidence["summary"]["scoreboard"]["beam"]["net_eur"]]
    frame = pd.DataFrame({"Event": [3, 5, 9], "Net EUR": amounts})
    figure = go.Figure(go.Scatter(x=frame.Event.tolist(), y=frame["Net EUR"].tolist()))
    return [viz.Section("Synthetic net EUR", "Summary " + evidence["summary_sha256"],
                        frame, figure)]


class ActiveElements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.external = []
        self.inline = 0
        self.cells = []
        self.in_cell = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "link", "img", "iframe", "source", "object"}:
            for key in ("src", "href", "data", "srcset"):
                if key in attrs:
                    self.external.append(attrs[key])
        if tag == "script":
            self.inline += 1
        if tag == "td":
            self.in_cell = True

    def handle_endtag(self, tag):
        if tag == "td":
            self.in_cell = False

    def handle_data(self, data):
        if self.in_cell:
            self.cells.append(data)


class InsightsReport(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.reports = self.root / "Output" / "Reports"
        self.opt = self.reports / "Optimization"
        self.opt.mkdir(parents=True)
        self.old = saved(self.opt, "summary_older.json", -4.25)
        self.new = saved(self.opt, "summary_current.json", 18.0)
        self.run = report.read_run(self.old)
        self.enterContext(patch.object(viz, "BUILDERS", (("Net EUR", synthetic),)))

    def test_summary_snapshot_and_two_reports_preserve_files(self):
        files = [self.old, self.new, self.opt / "state.json", self.opt / "graph.html"]
        for path in files[2:]:
            path.write_text("synthetic", encoding="utf-8")
        before = [hashlib.sha256(p.read_bytes()).digest() for p in files]
        runs, problems = report.discover(self.reports)
        self.assertFalse(problems)
        paths = []
        for run in runs.values():
            path = report.write_report(run, report.prepare_run(run), self.reports)
            paths.append(path)
        self.assertEqual(len(set(paths)), 2)
        for path in paths:
            parser = ActiveElements()
            parser.feed(path.read_text(encoding="utf-8"))
            amount = "-4.25" if self.run.digest in path.name else "18.0"
            self.assertEqual(parser.cells, ["3", "0.0", "5", "—", "9", amount])
        self.assertEqual(before, [hashlib.sha256(p.read_bytes()).digest() for p in files])

    def test_incomplete_publication_and_malformed_section(self):
        self.new.write_text("{", encoding="utf-8")
        self.new.with_suffix(".json.tmp").write_text("{}", encoding="utf-8")
        runs, problems = report.discover(self.reports)
        self.assertEqual(list(runs), [self.run.digest])
        self.assertIn(self.new.name, problems[0])

        def malformed(evidence):
            return evidence["summary"]["scoreboard"]["beam"]["net_eur"].get("events")

        with patch.object(viz, "BUILDERS", (("one", synthetic), ("broken", malformed),
                                            ("three", synthetic))):
            sections = report.prepare_run(self.run)
        bad_figure, = synthetic({"summary": self.run.summary, "summary_sha256": self.run.digest})
        bad_figure.title = "Broken trace"
        bad_figure.figure.update_layout(meta=object())
        sections.insert(1, bad_figure)
        html = report.render_html(self.run, sections)
        parser = ActiveElements()
        parser.feed(html)
        self.assertEqual(parser.inline, 3)  # two figures and one shared library
        self.assertFalse(parser.external)
        self.assertEqual(parser.cells, ["3", "0.0", "5", "—", "9", "-4.25"] * 2)
        self.assertIn("malformed", html)
        self.assertIn("Saved values could not be displayed", html)
        self.assertIn(report.EMPTY, report.render_html(self.run, []))

    def test_comparable_raw_input_identity(self):
        path = self.root / "synthetic-input.csv"
        path.write_bytes(b"synthetic A")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self.run.summary["grid_fingerprint"] = digest
        with patch.object(report.constants, "DATA_FILE", path):
            self.assertIn("unknown", self.run.input_status())
            self.run.summary["input_csv_sha256"] = digest
            self.assertIn("Verified input match.", self.run.input_status())
            path.write_bytes(b"synthetic B")
            self.assertIn("Verified input mismatch.", self.run.input_status())
            path.unlink()
            self.assertIn("unknown", self.run.input_status())

    def test_escaped_text_and_trace_values(self):
        section, = report.prepare_run(self.run)
        self.assertEqual(json.loads(section.figure.to_json())["data"][0]["y"], [0.0, None, -4.25])
        injection = '</script><img src="https://synthetic.invalid/asset">'
        section.figure.update_layout(title=injection)
        section.frame["Label"] = injection
        section.title = self.run.summary["opt_run_id"] = injection
        parser = ActiveElements()
        parser.feed(report.render_html(self.run, [section]))
        self.assertFalse(parser.external)
        self.assertIn(injection, parser.cells)
        parser.feed(injection)
        self.assertEqual(parser.external, ["https://synthetic.invalid/asset"])

    def test_module_cli_in_unrelated_directory(self):
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (ROOT / "src", ROOT))),
                   DYNAMIX_OUTPUT_DIR=str(self.reports.parent))
        child = subprocess.run([sys.executable, "-m", "dynamix.insights_report", str(self.old)],
                               cwd=self.root, env=env, text=True, capture_output=True, timeout=60)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertTrue(Path(child.stdout.strip()).is_relative_to(self.reports / "Insights"))
        self.assertIn(self.run.digest, Path(child.stdout.strip()).read_text(encoding="utf-8"))

    @unittest.skipUnless(sys.platform in {"win32", "linux"}, "Windows or Linux process isolation")
    def test_browser_worker_cleans_descendants_on_exit_error_and_timeout(self):
        # A synthetic launcher hands off to a detached listener. Its open socket
        # lets us test liveness without looking up or terminating unrelated PIDs.
        listener = self.root / "synthetic_listener.py"
        listener.write_text(
            "import os, socket, sys, time\n"
            "from pathlib import Path\n"
            "if hasattr(os, 'setsid'): os.setsid()\n"
            "sock = socket.socket()\nsock.bind(('127.0.0.1', 0))\nsock.listen()\n"
            "Path(sys.argv[1]).write_text(str(sock.getsockname()[1]))\ntime.sleep(30)\n",
            encoding="utf-8")
        launcher = self.root / "synthetic_launcher.py"
        launcher.write_text(
            "import subprocess, sys, time\nfrom pathlib import Path\n"
            "subprocess.Popen([sys.executable, sys.argv[1], sys.argv[2]], "
            "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
            "while not Path(sys.argv[2]).exists(): time.sleep(0.01)\n"
            "if sys.argv[3] == 'timeout': time.sleep(30)\n"
            "sys.exit(7 if sys.argv[3] == 'error' else 0)\n", encoding="utf-8")
        for mode, expected in (("success", 0), ("error", 7), ("timeout", 1)):
            with self.subTest(mode=mode):
                port_file = self.root / mode
                result = run_browser_command([sys.executable, str(launcher), str(listener),
                                              str(port_file), mode], self.root, timeout=4)
                self.assertEqual(result.returncode, expected, result.stderr[-2000:])
                port = int(port_file.read_text())
                with socket.socket() as sock:
                    self.assertNotEqual(sock.connect_ex(("127.0.0.1", port)), 0)

    def test_browser_renders_offline_and_detects_external_request(self):
        chrome = os.environ.get("DYNAMIX_TEST_BROWSER")
        if not chrome:
            self.skipTest("Set DYNAMIX_TEST_BROWSER to a dedicated Chromium executable")
        if sys.platform not in {"win32", "linux"}:
            self.skipTest("Browser process isolation is available on Windows and Linux")
        self.assertTrue(Path(chrome).is_absolute() and Path(chrome).is_file(),
                        "DYNAMIX_TEST_BROWSER must name an existing absolute executable")
        profile = self.root / "profile"

        def dump(path):
            command = [chrome, "--headless", "--no-sandbox", "--disable-gpu",
                       "--disable-background-networking", "--disable-extensions",
                       "--proxy-server=127.0.0.1:9", "--host-resolver-rules=MAP * ~NOTFOUND",
                       f"--user-data-dir={profile}", "--dump-dom",
                       "--virtual-time-budget=5000", path.as_uri()]
            return run_browser_command(command, self.root)

        trivial = self.root / "browser-capability.html"
        trivial.write_text("<p>offline-browser-ready</p>", encoding="utf-8")
        child = dump(trivial)
        self.assertEqual(child.returncode, 0, child.stderr[-2000:])
        self.assertIn(b"<p>offline-browser-ready</p>", child.stdout, child.stderr[-2000:])
        target = report.write_report(self.run, report.prepare_run(self.run), self.reports)
        # Inspect actual runtime resource attempts and rendered cells inside the local document.
        probe = """<pre id="audit"></pre><script>
        addEventListener('load',()=>setTimeout(()=>{
          const urls=performance.getEntriesByType('resource').map(e=>e.name);
          const cells=Array.from(document.querySelectorAll('td'),c=>c.textContent);
          const traces=document.querySelectorAll('.scatterlayer .trace').length;
          document.querySelector('#audit').textContent=JSON.stringify({urls,cells,traces});
        },100));</script>"""
        source = target.read_text(encoding="utf-8")
        for fault in (False, True):
            external = '<img src="https://synthetic.invalid/fault">' if fault else ""
            test_file = self.root / "browser-check.html"
            test_file.write_text(source.replace("</body></html>", external + probe + "</body></html>"),
                                 encoding="utf-8")
            child = dump(test_file)
            self.assertEqual(child.returncode, 0)
            dom = child.stdout.decode("utf-8")
            self.assertIn('<pre id="audit">', dom, "Browser returned no report audit element")
            audit = json.loads(dom.split('<pre id="audit">', 1)[1].split("</pre>", 1)[0])
            self.assertEqual(audit["traces"], 1)
            self.assertEqual(audit["cells"], ["3", "0.0", "5", "—", "9", "-4.25"])
            requests = [url for url in audit["urls"] if url.startswith(("http:", "https:"))]
            self.assertEqual(requests, ["https://synthetic.invalid/fault"] if fault else [])
