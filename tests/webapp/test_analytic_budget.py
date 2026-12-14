import unittest


class AnalyticBudgetPage(unittest.TestCase):
    def test_optimize_and_forecast_pass_selected_ticket_count(self):
        try:
            from streamlit.testing.v1 import AppTest
        except ModuleNotFoundError as exc:
            if exc.name == "streamlit":
                self.skipTest("Streamlit GUI extra absent")
            raise
        for action, key in (("optimize", "opt_max_tickets"), ("forecast", "fc_max")):
            with self.subTest(action=action):
                page = AppTest.from_string("""
from types import SimpleNamespace
from unittest.mock import patch
from dynamix.webapp import app, runner
import streamlit as st
def capture(action, options, **kwargs):
    cmd = runner.build_command(action, options)
    st.text(cmd[cmd.index("--max-tickets") + 1])
with patch.object(app, "render_job_panel", capture), patch.object(app.optimize_results, "latest_summary", return_value=None), patch.object(app.optimize_results, "latest_walkforward", return_value=None):
    app.page_ACTION(SimpleNamespace(has_training=True))
""".replace("ACTION", action)).run()
                self.assertFalse(page.exception)
                self.assertEqual(page.text[0].value, "5")
                widget = page.number_input(key=key)
                self.assertEqual((widget.min, widget.max), (1, 5))
                widget.set_value(1).run()
                self.assertFalse(page.exception)
                self.assertEqual(page.text[0].value, "1")
