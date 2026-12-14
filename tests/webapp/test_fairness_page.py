import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import pandas as pd

from dynamix.demo import generate


class FairnessPage(unittest.TestCase):
    def setUp(self):
        try:
            from streamlit.testing.v1 import AppTest
        except ModuleNotFoundError as exc:
            if exc.name == "streamlit":
                self.skipTest("Streamlit GUI extra absent")
            raise
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = root / "synthetic-main-plant.csv"
        generate(path, 200, 14001, ball=1, weight=10)
        frame = pd.read_csv(path)
        frame["Date"] = pd.date_range("2022-03-25", periods=len(frame)).strftime("%d/%m/%Y")
        frame.to_csv(path, index=False)
        self.enterContext(patch.dict(os.environ, DYNAMIX_DATA_FILE=str(path)))
        self.page = AppTest.from_string("from dynamix.webapp.app import _render_fairness\n_render_fairness()")
        self.root = root

    def test_operator_sees_named_plant_and_unavailable_stars(self):
        page = self.page.run()
        self.assertFalse(page.dataframe)
        self.assertFalse(page.exception)
        page.checkbox[0].check().run()
        self.assertFalse(page.exception)
        self.assertTrue(any("main ball 1" in line.value for line in page.markdown))
        self.assertTrue(any("Star results are unavailable" in line.value for line in page.caption))
        self.assertEqual(len(page.selectbox[0].options), 5)
        page.checkbox(key="fairness_dates").check().run()
        self.assertFalse(page.exception)
        self.assertEqual(len(page.selectbox[0].options), 7)
        page.text_input[0].set_value(str(self.root / "absent.csv")).run()
        self.assertTrue(page.error)
        self.assertFalse(page.dataframe)

    def test_mismatched_attachment_hides_results(self):
        with patch("streamlit.file_uploader", return_value=io.BytesIO(b'{"sha256":"wrong"}')):
            page = self.page.run()
            page.checkbox(key="fairness_requested").check().run()
            self.assertFalse(page.exception)
            self.assertIn("does not match", page.error[0].value)
            self.assertFalse(page.dataframe)
