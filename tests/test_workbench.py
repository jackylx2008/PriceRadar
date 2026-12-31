import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from flows.modules.jd_phone import search
from flows.modules.price_history import amount, product_url
from flows.workflows.workbench import Workbench


class WorkbenchTests(unittest.TestCase):
    @patch("flows.modules.jd_phone.time.sleep")
    @patch("flows.modules.jd_phone.check_screen")
    @patch("flows.modules.jd_phone.focus", side_effect=["demo.SearchActivity"] * 2 + ["demo.ProductListActivity"])
    @patch("flows.modules.jd_phone.adb", return_value=b"")
    def test_search(self, adb, *_):
        self.assertTrue(search("示例 & demo", 15))
        self.assertIn("%26", " ".join(adb.call_args_list[0].args[1:]))
        adb.assert_called_with(15, "shell", "input", "keyevent", "KEYCODE_ENTER")

    @patch("flows.workflows.workbench.search", return_value=True)
    def test_confirm(self, _):
        with TemporaryDirectory() as folder:
            db = Path(folder) / "demo.sqlite3"
            app = Workbench(db, 10, 0.5)
            query = app.handle("search", {"keyword": "demo"})
            self.assertEqual(app.handle("history", {})["rows"], [])
            data = dict(token=query["token"], title="sample", shop="demo店", variant="标准版", url="12345678", price="99.90")
            app.handle("save", data)
            with self.assertRaises(ValueError):
                app.handle("save", data)
            row, = Workbench(db, 10, 0.5).handle("history", {})["rows"]
            self.assertEqual(row["shop"], "demo店")
            self.assertEqual(row["variant"], "标准版")
            self.assertEqual(row["fen"], 9990)
            self.assertEqual(row["queried"], query["queried"])
            self.assertEqual(row["url"], "https://item.jd.com/12345678.html")

    def test_validation(self):
        for value in ("-1", "0", "1.234", "NaN"):
            with self.assertRaises(ValueError):
                amount(value)
        with self.assertRaises(ValueError):
            product_url("https://item.jd.com.example/12345678.html")
        self.assertEqual(product_url("demo https://u.jd.com/demo?x=1"), "https://u.jd.com/demo")


class OfferTests(unittest.TestCase):
    def test_detail(self):
        from flows.modules.jd_offers import selected_info, sku_from
        rows = [("109元", [0, 12, 30, 15]), ("已选：标准版，1件", [0, 40, 50, 45]),
                ("199元", [0, 55, 30, 60]), ("商品编号", [0] * 4), ("12345678", [0] * 4)]
        info, _ = selected_info(rows)
        self.assertEqual((info["variant"], info["price"]), ("标准版，1件", "109"))
        self.assertEqual(sku_from(rows), "12345678")
        self.assertEqual(sku_from(rows + [("商品编号", []), ("12345679", [])]), "")

    def test_reject_ambiguous(self):
        from flows.modules.android import CaptureError
        from flows.modules.jd_offers import selected_info
        with self.assertRaises(CaptureError):
            selected_info([("99元", [0, 1, 10, 2]), ("199元", [0, 4, 10, 6]), ("已选：示例", [0, 10, 10, 20])])
