"""京东核价的脱敏样本与独立入口测试。"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from flows.modules.jd_checkout import Snapshot, verify
from flows.workflows.verify_jd_flow import InvalidSnapshot, run

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "tests" / "fixtures" / "jd_demo.json"


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(DEMO.read_text(encoding="utf-8"))
        self.quote = self.payload["quote"]

    def check_quote(self):
        return verify(Snapshot.model_validate(self.payload))

    def test_demo_ignores_unclaimed_coupon(self):
        result = run(DEMO)
        self.assertEqual(result.status, "verified")
        self.assertEqual(result.payable_fen, 89900)

    def test_bundle_quantities_and_names(self):
        parts = self.quote["selection"]["bundle"]
        parts["Demo-B1 电池"] = 1
        self.assertEqual(self.check_quote().status, "review")
        parts["Demo-B1 电池"] = 2
        parts["其他镜头"] = parts.pop("Demo-L1 镜头")
        self.assertIsNone(self.check_quote().payable_fen)

    def test_different_selection(self):
        for key in ("model", "name", "sku", "shop", "region"):
            with self.subTest(key=key):
                selection = self.quote["selection"]
                selection[key] = "其他"
                self.assertIsNone(self.check_quote().payable_fen)
                selection[key] = self.payload["target"][key]

    def test_estimate_cannot_become_payable(self):
        self.quote.update(source="estimate", estimate_fen=86900)
        result = self.check_quote()
        self.assertEqual(result.status, "reference")
        self.assertIsNone(result.payable_fen)

    def test_out_of_stock(self):
        self.quote["in_stock"] = False
        self.assertEqual(self.check_quote().status, "unavailable")

    def test_missing_conditions(self):
        for field in ("shipping_fen", "mandatory_fees_fen", "discounts", "subtotal_fen",
                      "payable_fen", "plus_active", "in_stock", "single_bundle"):
            with self.subTest(field=field):
                original = self.quote.pop(field)
                self.assertEqual(self.check_quote().status, "review")
                self.quote[field] = original

    def test_inactive_plus_and_mixed_cart(self):
        for field in ("plus_active", "single_bundle"):
            with self.subTest(field=field):
                self.quote[field] = False
                self.assertIsNone(self.check_quote().payable_fen)
                self.quote[field] = True

    def test_ambiguous_discount(self):
        self.quote["discounts"][0].pop("attributable")
        self.assertEqual(self.check_quote().status, "review")

    def test_one_cent_discrepancy(self):
        self.quote["payable_fen"] -= 1
        self.assertEqual(self.check_quote().status, "review")

    def test_free_shipping_and_no_discount(self):
        self.quote.update(shipping_fen=0, mandatory_fees_fen=123, discounts=[], payable_fen=100123)
        self.assertEqual(self.check_quote().payable_fen, 100123)

    def test_invalid_amounts_and_bool_quantity(self):
        with tempfile.TemporaryDirectory() as folder:
            sample = Path(folder) / "sample.json"
            for value in (0, -1, 89900.0, True, "89900"):
                with self.subTest(value=value):
                    self.quote["payable_fen"] = value
                    sample.write_text(json.dumps(self.payload), encoding="utf-8")
                    with self.assertRaises(InvalidSnapshot):
                        run(sample)
            self.quote["payable_fen"] = 89900
            self.quote["selection"]["bundle"]["Demo-C1 机身"] = True
            sample.write_text(json.dumps(self.payload), encoding="utf-8")
            with self.assertRaises(InvalidSnapshot):
                run(sample)

    def test_duplicate_field(self):
        with tempfile.TemporaryDirectory() as folder:
            sample = Path(folder) / "sample.json"
            sample.write_text('{"target": {}, "target ": {}}', encoding="utf-8")
            with self.assertRaisesRegex(InvalidSnapshot, "重复"):
                run(sample)

    def test_cli_exit_codes_and_log_privacy(self):
        # 将入口复制到临时项目，确保测试不在同步目录产生运行日志。
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            for filename in ("config.yaml", "logging_config.py"):
                shutil.copyfile(ROOT / filename, project / filename)
            shutil.copytree(ROOT / "flows", project / "flows", ignore=shutil.ignore_patterns("__pycache__"))
            path = project / "sample.json"
            for source, expected in (("checkout", 0), ("estimate", 1), ("demo-private", 2)):
                self.quote["source"] = source
                path.write_text(json.dumps(self.payload), encoding="utf-8")
                result = subprocess.run(
                    [sys.executable, "-m", "flows.verify_jd", "--input", path.name],
                    cwd=project, env={**os.environ, "PYTHONPATH": str(project)},
                    capture_output=True, text=True, encoding="utf-8", timeout=15,
                )
                self.assertEqual(result.returncode, expected, result.stderr)
                if expected == 0:
                    self.assertEqual(json.loads(result.stdout)["payable_fen"], 89900)
                self.assertNotIn("demo-private", result.stderr)
            log = (project / "logs" / "verify_jd.log").read_text(encoding="utf-8")
            for word in ("demo-private", "demo-sku", "89900"):
                self.assertNotIn(word, log)
