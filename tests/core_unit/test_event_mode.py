"""Characterize event-mode policy across package entry points and model helpers."""

import importlib
import logging
import unittest
import warnings
from unittest.mock import patch

from dynamix import constants, data_utils


EVENT_MODE_MODULES = (
    "candidate_grid", "darts_core", "data_utils", "dynamix_core",
    "entrypoints.gui", "entrypoints.run_cli", "pce_narx", "plotting",
)


class UnreadableMode:
    def __str__(self):
        raise ValueError("unreadable index mode")


class TestEventMode(unittest.TestCase):
    def _import_module(self, name):
        # The GUI configures logging and output directories at import time.
        with (patch.object(data_utils, "ensure_output_dirs"),
              patch.object(logging, "FileHandler", return_value=logging.NullHandler()),
              patch.object(logging, "basicConfig"), warnings.catch_warnings()):
            try:
                return importlib.import_module(f"dynamix.{name}")
            except ModuleNotFoundError as exc:
                if name == "entrypoints.gui" and exc.name in {"tkinter", "_tkinter"}:
                    self.skipTest("GUI event-mode check requires Tk")
                raise

    def test_reads_current_mode_and_falls_back_to_calendar(self):
        for name in EVENT_MODE_MODULES:
            with self.subTest(module=name):
                helper = self._import_module(name)._is_event_mode
                # Change settings after capturing the function to catch cached results.
                for mode, expected in (
                    ("event", True), ("calendar", False), (" \tEvEnT \n", True),
                    (UnreadableMode(), False),
                ):
                    with self.subTest(mode=mode):
                        with patch.object(constants, "INDEX_MODE", mode):
                            self.assertIs(helper(), expected)
                with patch.object(constants, "INDEX_MODE", "event"):
                    del constants.INDEX_MODE
                    self.assertIs(helper(), False)

    def test_all_callers_share_the_constants_function(self):
        for name in EVENT_MODE_MODULES:
            with self.subTest(module=name):
                self.assertIs(self._import_module(name)._is_event_mode,
                              getattr(constants, "_is_event_mode", None))
