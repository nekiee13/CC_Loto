"""Verify the installed launchers and the commands cited in user documentation."""

import contextlib
from importlib import metadata, util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import sysconfig
import tempfile
import tomllib
import types
import unittest
from unittest import mock
from urllib.parse import urlsplit
from urllib.request import url2pathname

from dynamix.webapp import launch


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src"
DOCS = ("README.md", "docs/User_manual.md")
SHELL_FENCES = {"bash", "console", "powershell", "sh", "shell"}
PYTHON_COMMANDS = {"python", "python.exe", "py"}
SHELL_COMMANDS = PYTHON_COMMANDS | {
    ".", "conda", "git", "pip", "Get-ChildItem", "Get-Item", "Join-Path",
    "New-Item", "Resolve-Path", "Select-Object", "Set-Location",
}
STANDARD_MODULES = {"unittest", "venv"}
FENCE = re.compile(r"^ {0,3}```([^\n]*)\n([\s\S]*?)^ {0,3}```[ \t]*$", re.MULTILINE)
INLINE_CODE = re.compile(r"`([^`]+)`")
COMMAND = re.compile(r"(\.|[A-Za-z0-9][A-Za-z0-9_.-]*)(?=\s|$)")
CONSOLE_NAME = re.compile(r"dynamix-[a-z0-9]+(?:-[a-z0-9]+)*")

# Examples can act on an installed environment, data, checkpoints or artifacts.
# Validate their names here and execute only the standalone launcher help contract.
EXAMPLE_EXCLUSIONS = {
    "dynamix-cli": "Computes forecasts and may load model runtimes.",
    "dynamix-gui": "Starts a persistent Streamlit server.",
    "dynamix-health": "Inspects configured data and runtimes. Deep examples run model probes.",
    "dynamix-opt": "Optimizes or forecasts against a configured grid or checkpoint.",
    "dynamix-report": "Reads a checkpoint and can write report artifacts.",
    "dynamix-stat": "Backtests or resumes with StatGrid and checkpoint writes.",
    "dynamix.demo": "Writes synthetic draw history.",
    "dynamix.detector_calibration": "Runs paired calibration and writes experiment artifacts.",
    "dynamix.detector_status": "Reports installed calibration evidence.",
    "dynamix.entrypoints.orchestrator": "Optimizes against generated or configured data.",
    "dynamix.entrypoints.run_cli": "Lists models or computes forecasts using the model runtime.",
    "dynamix.fairness": "Runs fairness analysis and writes a report.",
    "dynamix.stat": "Backtests and writes exports.",
    "gui.py": "Starts an interactive Tk window.",
    "orchestrator.py": "Optimizes or forecasts against a configured grid.",
    "run_cli.py": "Computes forecasts and may load model runtimes.",
    "run_tests.py": "Runs the selected test suite.",
    "stat.py": "Backtests and writes exports and checkpoints.",
    "stat_report.py": "Reads a checkpoint and can write reports.",
}

# Register in the launcher process so the witness reflects the module it actually loaded.
PROVENANCE_HOOK = """\
import atexit
import json
import os
from pathlib import Path
import sys

@atexit.register
def record_entrypoint():
    module = sys.modules.get(os.environ["DYNAMIX_TEST_ENTRY_MODULE"])
    if module is not None:
        witness = [os.path.realpath(sys.executable), os.path.realpath(module.__file__)]
        Path(os.environ["DYNAMIX_TEST_ENTRY_WITNESS"]).write_text(json.dumps(witness), encoding="utf-8")
"""


def _project():
    with (ROOT / "pyproject.toml").open("rb") as stream:
        return tomllib.load(stream)["project"]


def _looks_like_command(command):
    match = COMMAND.match(command)
    if not match:
        return False
    name = match[1]
    return (
        name in SHELL_COMMANDS
        or CONSOLE_NAME.fullmatch(name) is not None
        or (name.endswith(".py") and name in EXAMPLE_EXCLUSIONS)
        or re.search(r"\s--[a-z]", command) is not None
    )


def _shell_line_commands(line):
    shell_line = line.partition("#")[0].strip()
    if shell_line.startswith("$") and "=" in shell_line:
        shell_line = shell_line.partition("=")[2].strip().removeprefix("(").lstrip()
        if not COMMAND.match(shell_line):
            return
    for segment in re.split(r"\s+(?:&&|\|)\s+", shell_line):
        command = segment.strip()
        if command:
            yield command


def _document_commands(markdown):
    for fence in FENCE.finditer(markdown):
        language = fence[1].strip().lower()
        first_line = markdown.count("\n", 0, fence.start(2)) + 1
        if language and language not in SHELL_FENCES:
            continue
        for line_number, line in enumerate(fence[2].splitlines(), first_line):
            for command in _shell_line_commands(line):
                if language or _looks_like_command(command):
                    yield line_number, command

    prose = FENCE.sub(lambda match: "\n" * match[0].count("\n"), markdown)
    for inline in INLINE_CODE.finditer(prose):
        command = " ".join(line.strip().removeprefix(">").strip() for line in inline[1].splitlines())
        if _looks_like_command(command):
            yield prose.count("\n", 0, inline.start()) + 1, command


def _python_subject(command):
    arguments = command.split()
    if len(arguments) >= 3 and arguments[1] == "-m":
        name = arguments[2]
        if name in STANDARD_MODULES:
            return None
        target = SOURCE.joinpath(*name.split("."))
        if not (target.with_suffix(".py").is_file() or (target / "__main__.py").is_file()):
            raise ValueError(f"unknown Python module {name!r}")
        return name
    if len(arguments) >= 2 and arguments[1].endswith(".py"):
        return arguments[1]
    return None


def _example_subject(command, declared):
    match = COMMAND.match(command)
    if match is None:
        raise ValueError(f"unrecognized command {command!r}")
    name = match[1]
    if name in declared:
        return name
    if name in PYTHON_COMMANDS:
        name = _python_subject(command)
    elif name in SHELL_COMMANDS:
        return None
    elif not name.endswith(".py"):
        raise ValueError(f"unknown executable {name!r}")
    if name is not None and name.endswith(".py") and not (ROOT / name).is_file():
        raise ValueError(f"unknown repository script {name!r}")
    return name


def _check_examples(path, markdown, declared):
    subjects = set()
    for line, command in _document_commands(markdown):
        try:
            subject = _example_subject(command, declared)
            if subject is not None:
                if subject not in EXAMPLE_EXCLUSIONS:
                    raise ValueError(f"missing execution disposition for {subject!r}")
                subjects.add(subject)
        except ValueError as exc:
            raise ValueError(f"{path}:{line}: {exc}") from exc
    return subjects


def _installed_distribution(name):
    # The native runner prepends the checkout to sys.path, where setuptools can
    # leave egg-info. Only the installed dist-info carries the launcher's RECORD.
    locations = list(dict.fromkeys(sysconfig.get_path(kind) for kind in ("purelib", "platlib")))
    matches = list(metadata.Distribution.discover(name=name, path=locations))
    if len(matches) > 1:
        raise AssertionError(f"Multiple installed {name} distributions in this interpreter")
    return matches[0] if matches else None


def _launcher_environment(directory):
    env = os.environ.copy()
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONIOENCODING", None)
    env.update(
        PYTHONPATH=os.pathsep.join(map(str, (SOURCE, ROOT, directory))),
        PYTHONNOUSERSITE="1",
        PYTHONDONTWRITEBYTECODE="1",
        DYNAMIX_DATA_FILE=str(directory / "unused.csv"),
        DYNAMIX_OUTPUT_DIR=str(directory / "output"),
        DYNAMIX_MODEL_CACHE_DIR=str(directory / "model-cache"),
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
    )
    return env


class TestInstalledCommandContracts(unittest.TestCase):
    def _unbound_install(self, reason):
        instruction = "Install this checkout with python -m pip install -e ."
        message = f"{reason}. {instruction}"
        if os.environ.get("DYNAMIX_REQUIRE_INSTALLED_COMMANDS") == "1":
            self.fail(message)
        self.skipTest(message)

    def _candidate_distribution(self, name):
        dist = _installed_distribution(name)
        if dist is None:
            self._unbound_install(f"No installed {name} distribution in this interpreter")
        direct_url = json.loads(dist.read_text("direct_url.json") or "{}")
        source_url = urlsplit(direct_url.get("url", ""))
        target = Path(url2pathname(source_url.path)).resolve() if source_url.scheme == "file" else None
        if not direct_url.get("dir_info", {}).get("editable") or target is None:
            observed = target if target is not None else "no local checkout target"
            self._unbound_install(f"{name} has no editable checkout binding (observed: {observed})")
        if target != ROOT:
            self._unbound_install(f"{name} editable install points to {target}, expected {ROOT}")
        return dist

    def test_installed_console_scripts_show_help(self):
        project = _project()
        dist = self._candidate_distribution(project["name"])
        entries = [entry for entry in dist.entry_points if entry.group == "console_scripts"]
        declared = project["scripts"]
        self.assertEqual(len(entries), len(declared))
        self.assertEqual({entry.name: entry.value for entry in entries}, declared)
        scripts = Path(sysconfig.get_path("scripts")).resolve()
        self.assertIsNotNone(dist.files, "Installed distribution must record its launcher files")
        recorded = {dist.locate_file(file).resolve() for file in dist.files}
        gui = "GUI enabled" if util.find_spec("streamlit") else "GUI extra absent"
        print(f"Installed help profile: {sys.platform} ({gui})", flush=True)
        with tempfile.TemporaryDirectory(prefix="dynamix-help-") as temp:
            directory = Path(temp)
            cwd = directory / "cwd"
            cwd.mkdir()
            (directory / "sitecustomize.py").write_text(PROVENANCE_HOOK, encoding="utf-8")
            env = _launcher_environment(directory)
            for entry in sorted(entries, key=lambda item: item.name):
                with self.subTest(script=entry.name):
                    self._check_help(entry, scripts, recorded, cwd, env)
            self.assertEqual(list(cwd.iterdir()), [])

    def _check_help(self, entry, scripts, recorded, cwd, env):
        suffix = ".exe" if os.name == "nt" else ""
        launcher = scripts / (entry.name + suffix)
        self.assertIn(launcher.resolve(), recorded)
        self.assertTrue(launcher.is_file(), launcher)
        witness = cwd.parent / f"{entry.name}.json"
        child_env = dict(env, DYNAMIX_TEST_ENTRY_MODULE=entry.module, DYNAMIX_TEST_ENTRY_WITNESS=str(witness))
        result = subprocess.run(
            [str(launcher), "--help"], cwd=cwd, env=child_env,
            capture_output=True, timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        self.assertRegex(result.stdout.decode(errors="replace"), rf"(?im)^usage: {re.escape(entry.name)}(?:\s|$)")
        self.assertTrue(witness.is_file(), f"No executed-module witness for {entry.name}")
        interpreter, origin = map(Path, json.loads(witness.read_text(encoding="utf-8")))
        self.assertTrue(interpreter.samefile(sys.executable), f"Unexpected interpreter for {entry.name}")
        expected = SOURCE.joinpath(*entry.module.split(".")).with_suffix(".py")
        self.assertTrue(origin.samefile(expected), f"Unexpected imported module for {entry.name}")
        print(f"Installed {entry.name} --help passed from this checkout", flush=True)


class TestDocumentedCommandNames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.declared = _project()["scripts"]

    def test_documented_executables_and_runtime_dispositions(self):
        cited = set()
        for filename in DOCS:
            with self.subTest(document=filename):
                text = (ROOT / filename).read_text(encoding="utf-8")
                subjects = _check_examples(filename, text, self.declared)
                self.assertTrue(subjects, f"No command examples found in {filename}")
                cited.update(subjects)
        self.assertEqual(cited, EXAMPLE_EXCLUSIONS.keys())

    def test_invented_command_is_detected_in_each_document(self):
        for filename in DOCS:
            original = (ROOT / filename).read_text(encoding="utf-8")
            for example in ("`dynamix-invented-u7 --help`", "```bash\ndynamix-invented-u7 --help\n```"):
                with self.subTest(document=filename, example=example):
                    with self.assertRaisesRegex(ValueError, "unknown executable 'dynamix-invented-u7'"):
                        _check_examples(filename, f"{original}\n\n{example}\n", self.declared)
            with self.subTest(document=filename, example="unknown shell executable"):
                with self.assertRaisesRegex(ValueError, "unknown executable 'invented-command'"):
                    _check_examples(filename, f"{original}\n\n```bash\ninvented-command\n```\n", self.declared)

    def test_power_shell_directory_prefix_is_not_a_command(self):
        example = '```powershell\n$directory = "dynamix-demo-"\n```\n\nThe prefix is `dynamix-demo-`.\n'
        self.assertEqual(_check_examples("README.md", example, self.declared), set())


class TestGuiLauncherContracts(unittest.TestCase):
    def test_standalone_help_is_ascii_without_streamlit_or_subprocess(self):
        for option in ("-h", "--help"):
            with self.subTest(option=option), io.BytesIO() as raw:
                with io.TextIOWrapper(raw, encoding="cp1252", errors="strict") as output:
                    with (
                        mock.patch.object(sys, "argv", ["dynamix-gui", option]),
                        mock.patch.dict(sys.modules, {"streamlit": None}),
                        mock.patch.object(launch.subprocess, "call", side_effect=AssertionError("help launched a child")),
                        contextlib.redirect_stdout(output),
                    ):
                        self.assertEqual(launch.main(), 0)
                    output.flush()
                    help_text = raw.getvalue().decode("ascii")
                self.assertIn("Usage: dynamix-gui", help_text)
                self.assertIn(".[gui]", help_text)

    def test_launch_forwards_arguments_and_subprocess_status(self):
        for args in ([], ["--server.headless", "true", "--help"]):
            with (
                self.subTest(args=args),
                mock.patch.object(sys, "argv", ["dynamix-gui", *args]),
                mock.patch.dict(sys.modules, {"streamlit": types.ModuleType("streamlit")}),
                mock.patch.object(launch.subprocess, "call", return_value=7) as invoke,
            ):
                self.assertEqual(launch.main(), 7)
                invoke.assert_called_once_with([sys.executable, "-m", "streamlit", "run", str(launch.APP_PATH), *args])

    def test_launch_without_gui_extra_keeps_diagnostic(self):
        stderr = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["dynamix-gui"]),
            mock.patch.dict(sys.modules, {"streamlit": None}),
            mock.patch.object(launch.subprocess, "call") as invoke,
            contextlib.redirect_stderr(stderr),
        ):
            self.assertEqual(launch.main(), 1)
        invoke.assert_not_called()
        self.assertEqual(
            stderr.getvalue(),
            "Streamlit is not installed. Install the GUI extra first:\n"
            "    pip install -e .[gui]\n"
            "then run:  dynamix-gui\n",
        )
