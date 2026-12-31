"""逐店采集，按列表出现顺序去重。"""

import time

from flows.modules.android import CaptureError, adb
from flows.modules.jd_batch import LIST, close_panel, compact, configure, matches, model_matches, next_screen, sort_sales
from flows.modules.jd_offers import ListChanged, collect, require, shop_name, stores
from flows.modules.jd_phone import focus, search
from flows.modules.price_history import amount, history, product_url


def same_shop(label, actual):
    label, actual = compact(shop_name(label)), compact(shop_name(actual))
    return label == actual or (label.endswith("…") and len(label) >= 7 and actual.startswith(label[:-1]))


def compare(keyword, target, timeout, database, max_pages=8):
    if not search(keyword, timeout):
        raise CaptureError("未进入京东商品列表")
    size = sort_sales(timeout)
    seen = set()
    skipped = set()
    for page in range(max_pages):
        while len(seen) < 5:
            options = sorted(stores(timeout), key=lambda item: item["y"])
            item = next((x for x in options if not any(same_shop(x["shop"], old) or same_shop(old, x["shop"]) for old in seen | skipped)), None)
            if not item:
                break
            shop = item["shop"]
            result = {"shop": shop, "rank": len(seen) + 1}
            try:
                stores(timeout, item)
                configure(timeout, keyword, target)
                offer = collect(timeout)
                if not same_shop(shop, offer["shop"]):
                    raise CaptureError("详情店铺与列表不一致或未读取")
                shop = result["shop"] = offer["shop"]
                if not matches(target, offer["variant"], keyword) or not model_matches(keyword, offer["title"]):
                    raise CaptureError("型号或配置不一致")
                if not offer["sku"]:
                    raise CaptureError(f"已读到 {offer['variant']}，页面价 ¥{offer['price']}，缺少商品编号，未入库")
                url = product_url(offer["sku"])
                fen = amount(offer["price"])
                label = offer.get("price_label", "")
                title = offer["title"] + (f"（{label}）" if label else "")
                history(database, (keyword, title, url, fen, offer["queried"], shop, offer["variant"]))
                result.update(url=url, fen=fen, label=label, variant=offer["variant"], queried=offer["queried"])
            except ListChanged:
                skipped.add(shop)
                continue
            except CaptureError as exc:
                result["reason"] = str(exc)
            seen.add(shop)
            yield result
            if len(seen) == 5:
                return
            if focus(timeout).endswith(".ProductDetailActivity"):
                close_panel(timeout)
                require(timeout)
                adb(timeout, "shell", "input", "keyevent", "BACK")
                time.sleep(1)
            require(timeout, LIST)
        if page + 1 < max_pages:
            next_screen(timeout, size)
            skipped.clear()
