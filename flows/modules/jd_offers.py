"""从京东列表定位店铺，在详情页读取已选套餐和参数。"""

import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime

from flows.modules.android import CaptureError, adb, capture, check_screen
from flows.modules.jd_phone import focus
from flows.modules.price_ocr import read_lines

SHOP = re.compile(r"^[\w（）· -]{2,40}(?:旗舰店|专卖店|专营店|自营店|买手店|官方店|直营店)$")


def require(timeout, suffix="ProductDetailActivity"):
    check_screen(timeout)
    if not focus(timeout).endswith("." + suffix):
        raise CaptureError("手机页面不匹配，请回到京东对应页面后再试")


def shop_name(text):
    name = re.sub(r"\s+", "", text).rstrip("＞>〉，,》›")
    name = re.sub(r"^(?:逛过的店|本[周月]上新|[0-9.]+万?人来逛|超级店|新开店铺|新增[0-9万千.+]+关注)+", "", name)
    name = re.sub(r"^[^\s]{0,3}直播中(?=.{3,})", "", name)
    name = re.sub(r"[⋯…•]+$", "…", name)
    return re.sub(r"^dj[il1](?=大疆)", "DJI", name, flags=re.I)


def visible_shop(text):
    name = shop_name(text)
    if name.endswith(("官方旗", "京东自")):
        name += "…"
    if SHOP.fullmatch(name) or re.fullmatch(r"[\w（）·-]{4,40}(?:京东自营?|官方旗|旗舰|专卖)…", name):
        return name
    if text.endswith(("＞", "〉", ">", "›")) and re.fullmatch(r"[\w·-]{3,30}(?:数码|相机|摄影|电器)", name):
        return name
    return ""


class ListChanged(CaptureError):
    pass


def stores(timeout, selected=None, *, retry=True):
    require(timeout, "ProductListActivity")
    with capture(timeout) as frame:
        rows = read_lines(frame)
        size = frame.size
    found = []
    for row in rows:
        name = visible_shop(row["text"])
        x, y, w, h = row["box"]
        if not name or x < .27 or not .29 < y < .97:
            continue
        prices = [r for r in rows if r["box"][0] > .27 and .04 < y - r["box"][1] < .12
                  and re.search(r"[¥￥]\s*\d", r["text"])]
        if prices:
            found.append((name, round(y, 3), prices[0]["box"][1]))
    if selected is None:
        return [{"shop": name, "y": y} for name, y, _ in found]
    matches = [p for name, y, p in found if name == shop_name(selected["shop"]) and abs(y - selected["y"]) < .06]
    if not matches and retry:
        time.sleep(.5)
        return stores(timeout, selected, retry=False)
    if len(matches) != 1:
        raise ListChanged("搜索列表已变化，请重新读取商家")
    require(timeout, "ProductListActivity")
    adb(timeout, "shell", "input", "tap", str(round(size[0] * .16)), str(round(size[1] * matches[0])))
    time.sleep(1.5)
    require(timeout)


def nodes(timeout):
    for attempt in range(2):
        require(timeout)
        try:
            flags = ["--compressed"] if attempt else []
            raw = adb(timeout, "exec-out", "uiautomator", "dump", *flags, "/dev/tty")
            root = ET.fromstring(raw[raw.index(b"<hierarchy"):raw.index(b"</hierarchy>") + 12])
            if root.find(".//node") is not None:
                break
        except (ValueError, ET.ParseError, CaptureError):
            pass
        time.sleep(.5)
    else:
        raise CaptureError("无法读取京东控件，请关闭弹窗并等待页面稳定") from None
    result = []
    for node in root.iter("node"):
        a = node.attrib
        bounds = list(map(int, re.findall(r"-?\d+", a["bounds"])))
        if len(bounds) == 4:
            for key in ("text", "content-desc"):
                text = a.get(key, "").replace("\u200b", "").strip()
                if text:
                    result.append((text, bounds))
    return result


def selected_info(items):
    items = [(t, b) for t, b in items if b[3] > b[1]]
    variants = {}
    for text, bounds in items:
        match = re.search(r"(?:^|共\d+款[,，]\s*)已选[:：]\s*(.+)", text)
        if match:
            variants[match[1]] = bounds
    if len(variants) != 1:
        raise CaptureError("请返回商品顶部，确保能看到“已选”一栏")
    variant, box = next(iter(variants.items()))
    main_price = re.compile(r"(\d+(?:\.\d{1,2})?)元(?:[，,]\s*(全网低价|补贴到手价|券后价|新人到手价|到手价|京东价|全网热销))?")
    prices = list({(match[1], tuple(b)) for t, b in items
                   if b[1] < box[1] and (match := main_price.fullmatch(t))})
    if len(prices) > 1:
        primary = [(t, b) for t, b in prices if b[0] < box[2] * .16 and b[2] - b[0] >= box[2] * .5]
        if len(primary) == 1:
            prices = primary
    if len(prices) != 1:
        raise CaptureError("未找到唯一主价，请在详情页手动核对")
    price, area = prices[0]
    titles = [t for t, b in items if area[3] < b[1] < box[1] and len(t) >= 8 and not t.startswith(("共", "已选")) and b[2] - b[0] >= (area[2] - area[0]) * .7]
    preferred = [t for t in titles if variant.split("，")[0] in t]
    label = next((m[2] for t, b in items if tuple(b) == area and (m := main_price.fullmatch(t)) and m[2]), "")
    return {"variant": variant, "price": price, "price_label": label, "title": max(preferred or titles, key=len, default="")[:200]}, box


def sku_from(items):
    codes = {items[i + 1][0] for i, (text, _) in enumerate(items[:-1])
             if text == "商品编号" and re.fullmatch(r"[0-9]{6,20}", items[i + 1][0])}
    return codes.pop() if len(codes) == 1 else ""


def detail(timeout):
    for attempt in range(3):
        try:
            return selected_info(nodes(timeout))
        except CaptureError as exc:
            if attempt == 2 or "无法读取京东控件" in str(exc):
                raise
            if "已选" in str(exc) and attempt == 1:
                require(timeout)
                with capture(timeout) as frame:
                    w, h = frame.size
                adb(timeout, "shell", "input", "swipe", str(w // 2), str(int(h * .73)),
                    str(w // 2), str(int(h * .61)), "550")
            time.sleep(.7)


def collect(timeout, choose=False):
    info, box = detail(timeout)
    require(timeout)
    if choose:
        adb(timeout, "shell", "input", "tap", str((box[0] + box[2]) // 2), str((box[1] + box[3]) // 2))
        return {}
    info.update(queried=datetime.now().astimezone().isoformat(timespec="seconds"), shop="", sku="")
    with capture(timeout) as frame:
        w, h = frame.size
    for step in range(9):
        require(timeout)
        adb(timeout, "shell", "input", "swipe", str(int(w * .58)), str(int(h * .80)), str(int(w * .58)), str(int(h * (.43 if info["shop"] else .30))), "590")
        time.sleep(.65)
        try:
            items = nodes(timeout)
        except CaptureError:
            require(timeout)
            if step >= 6:
                raise
            continue
        shops = {shop_name(t) for t, _ in items if SHOP.fullmatch(shop_name(t)) or t.endswith(("数码相机", "摄影器材"))}
        if len(shops) == 1 and not info["shop"]:
            info["shop"] = shops.pop()
        info["sku"] = sku_from(items) or info["sku"]
        if info["sku"] and info["shop"]:
            break
    require(timeout)
    return info
