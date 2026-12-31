import unittest
from unittest.mock import patch

from PIL import Image

from flows.modules.price_ocr import candidates
from flows.workflows.capture_android_flow import run


class PriceTests(unittest.TestCase):
    def test_amounts(self):
        row = {"text": "样例 ¥899.50 ￥1,234.5 ¥20", "confidence": 0.5, "box": [0, 0, 1, 1]}
        self.assertEqual([p["amount_fen"] for p in candidates([row], 0.5)], [89950, 123450, 2000])
        self.assertEqual(candidates([row], 0.6), [])
        row["text"] = "¥1.234 ¥0 ¥12,34 899 ¥50%"
        self.assertEqual(candidates([row], 0.5), [])

    @patch("flows.workflows.capture_android_flow.capture")
    @patch("flows.workflows.capture_android_flow.recognize")
    def test_review_only(self, recognize, capture):
        capture.side_effect = lambda timeout: Image.new("RGB", (10, 10))
        recognize.return_value = []
        self.assertEqual(run(15, 0.5)["status"], "no_candidates")
        recognize.return_value = [{"amount_fen": 89950}]
        self.assertEqual(run(15, 0.5)["status"], "needs_review")
