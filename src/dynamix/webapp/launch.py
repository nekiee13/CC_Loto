# ------------------------
# src/dynamix/webapp/launch.py
# ------------------------
"""
Launcher for the Streamlit GUI (the ``dynamix-gui`` console script).

Standalone help is available without Streamlit. Launching the app checks for the
``[gui]`` extra before forwarding arguments to ``python -m streamlit run <app.py>``.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

APP_PATH = Path(__file__).resolve().with_name("app.py")


def main() -> int:
    """Print launcher help or run the app and return the subprocess exit code."""
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(
            "Usage: dynamix-gui [STREAMLIT_ARGS ...]\n"
            "       dynamix-gui --help\n\n"
            "Launch the DynaMix browser app. Extra arguments go to Streamlit.\n"
            'Install the GUI extra with python -m pip install -e ".[gui]".\n'
            "For Streamlit options, run python -m streamlit run --help."
        )
        return 0

    try:
        import streamlit  # noqa: F401  (presence check only)
    except Exception:
        print(
            "Streamlit is not installed. Install the GUI extra first:\n"
            "    pip install -e .[gui]\n"
            "then run:  dynamix-gui",
            file=sys.stderr,
        )
        return 1

    cmd = [sys.executable, "-m", "streamlit", "run", str(APP_PATH), *sys.argv[1:]]
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
