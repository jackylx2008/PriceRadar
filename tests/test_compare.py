from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from flows.modules.jd_batch import matches, model_matches
from flows.modules.price_history import history
from flows.workflows.compare import compare


class CompareTests(TestCase):
    def test_same_configuration(self):
        self.assertTrue(matches("标准版,官方标配", "标准版本，官方标配，1件"))
        self.assertFalse(matches("标准版", "标准版本+礼盒套装"))
        self.assertFalse(matches("标准版", "标准版本，2件"))
        self.assertFalse(model_matches("demo 4", "Demo 4P"))
        self.assertTrue(model_matches("demo 4p", "Demo 4P 标准版"))

    def test_five_unique_shops(self):
        with TemporaryDirectory() as folder, ExitStack() as stack:
            db = Path(folder) / "demo.sqlite3"
            shops = [{"shop": f"demo{i}专卖店", "y": i} for i in [1, 1, 2, 3, 4, 5, 6]]
            mocks = {name: stack.enter_context(patch("flows.workflows.compare." + name))
                     for name in ("search", "sort_sales", "stores", "configure", "collect", "focus", "require")}
            mocks["stores"].return_value = shops
            mocks["focus"].return_value = "demo.ProductListActivity"
            mocks["collect"].side_effect = [
                dict(shop=f"demo{i}专卖店", title="Demo 4P", price="99.99", queried="demo",
                     variant="标准版" if i != 2 else "长续航版", sku=str(100000 + i)) for i in range(1, 6)]
            results = list(compare("demo 4p", "标准版", 15, db))
            self.assertEqual(len(results), 5)
            self.assertIn("reason", results[1])
            self.assertEqual(len(history(db)), 4)
            self.assertEqual(results[0]["fen"], 9999)

    def test_shop_badges(self):
        from flows.modules.jd_offers import shop_name
        for prefix in ("本周上新 ", "超级店 ", "逛过的店"):
            self.assertEqual(shop_name(prefix + "DJl大疆示例专卖店＞"), "DJI大疆示例专卖店")
        self.assertNotEqual(shop_name("示例专卖店"), shop_name("示例旗舰店"))

    def test_standard_with_model(self):
        self.assertTrue(matches("标准版", "标准版本，官方标配，1件"))
        self.assertTrue(matches("标准版", "Demo 4P 标准版（珠光白），官方标配，1件", "demo 4p"))
        self.assertFalse(matches("标准版", "Demo 4 标准版（珠光白），官方标配，1件", "demo 4p"))
        self.assertFalse(matches("标准版", "Demo 4P 标准版+128G，官方标配，1件", "demo 4p"))
        self.assertFalse(matches("标准版", "标准版，官方标配，延保，1件"))
        self.assertTrue(model_matches("示例demo 4P", "示例（品牌）Demo 4P双镜头"))

    def test_duplicate_selected_labels(self):
        from flows.modules.jd_offers import selected_info
        rows = [("99元", [0, 10, 70, 20]), ("示例 Demo 4P 相机", [0, 25, 100, 35]),
                ("共5款, 已选：标准版，1件", [0, 40, 100, 55]), ("已选：标准版，1件", [10, 45, 70, 55])]
        info, _ = selected_info(rows)
        self.assertEqual(info["title"], "示例 Demo 4P 相机")
        self.assertEqual(info["variant"], "标准版，1件")

    def test_partial_shop_label(self):
        from flows.modules.jd_offers import visible_shop
        from flows.workflows.compare import same_shop
        self.assertEqual(visible_shop("本月上新 示例专卖店＞"), "示例专卖店")
        self.assertEqual(visible_shop("2.2万人来逛 示例数码专营店＞"), "示例数码专营店")
        label = visible_shop("新增1.1万关注 DJl大疆官方旗⋯")
        self.assertTrue(same_shop(label, "DJI大疆官方旗舰店"))
        self.assertFalse(same_shop(label, "DJI大疆示例专卖店"))
        self.assertFalse(same_shop(label, ""))
        self.assertTrue(same_shop("小直播中 DJl大疆创新京东自⋯", "DJI大疆创新京东自营旗舰店"))

    def test_standard_kit(self):
        self.assertTrue(matches("标准版", "标准套装（珠光白），官方标配，1件", "大疆 Pocket 4P"))
        self.assertFalse(matches("标准版", "标准套装（珠光白），官方标配，1件", "Demo"))
        self.assertFalse(matches("标准版", "标准套装（珠光白），官方标配+激活后发，1件", "大疆 Pocket 4P"))

    @patch("flows.modules.jd_offers.require")
    @patch("flows.modules.jd_offers.time.sleep")
    @patch("flows.modules.jd_offers.adb")
    def test_retry_dump(self, adb, *_):
        from flows.modules.jd_offers import nodes
        adb.side_effect = [b"Killed", b'<hierarchy><node text="demo" bounds="[1,1][9,9]"/></hierarchy>done']
        self.assertEqual(nodes(15), [("demo", [1, 1, 9, 9])])
        self.assertIn("--compressed", adb.call_args.args)

    @patch("flows.modules.jd_batch.time.sleep")
    @patch("flows.modules.jd_batch.require")
    @patch("flows.modules.jd_batch.tap")
    @patch("flows.modules.jd_batch.screen")
    def test_sort_with_banner(self, screen, tap, *_):
        from flows.modules.jd_batch import sort_sales
        label = {"text": "销量", "box": [.6, .4, .1, .02]}
        screen.return_value = ([label, {"text": "综合推荐", "box": [.3, .4, .1, .02]}], (100, 200))
        self.assertEqual(sort_sales(10), (100, 200))
        tap.assert_called_once()

    def test_labelled_price(self):
        from flows.modules.jd_offers import selected_info
        from flows.modules.android import CaptureError
        rows = [("99.90元，全网低价", [0, 10, 70, 20]), ("白条减5元", [0, 23, 30, 25]),
                ("示例 Demo 4P 相机", [0, 26, 100, 35]), ("已选：标准版，1件", [10, 45, 70, 55])]
        info, _ = selected_info(rows)
        self.assertEqual((info["price"], info["price_label"]), ("99.90", "全网低价"))
        rows[0] = ("12元，分期月供", [0, 10, 70, 20])
        with self.assertRaises(CaptureError):
            selected_info(rows)

    @patch("flows.modules.jd_batch.tap")
    @patch("flows.modules.jd_batch.screen")
    @patch("flows.modules.jd_batch.panel_visible", return_value=True)
    @patch("flows.modules.jd_batch.close_panel")
    @patch("flows.modules.jd_batch.time.sleep")
    @patch("flows.modules.jd_batch.collect")
    @patch("flows.modules.jd_batch.detail")
    def test_choose_standard_only(self, detail, collect, sleep, close, panel, screen, tap):
        from flows.modules.jd_batch import configure
        detail.side_effect = [
            ({"title": "Demo 4P", "variant": "长续航版，官方标配，1件"}, []),
            ({"title": "Demo 4P", "variant": "Demo 4P 标准版（珠光白），官方标配，1件"}, []),
        ]
        option = {"text": "Demo 4P 标准版（珠光白）", "box": [.1, .5, .3, .02]}
        screen.return_value = ([option, dict(option, text="Demo 4P 标准版+128G")], (100, 200))
        configure(15, "Demo 4P", "标准版")
        tap.assert_called_once_with(15, "ProductDetailActivity", option, (100, 200))
