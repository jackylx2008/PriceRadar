"""京东销量列表与已选配置核对。"""

import re
import time

from flows.modules.android import CaptureError, adb, capture
from flows.modules.jd_offers import collect, detail, require
from flows.modules.price_ocr import read_lines

LIST = "ProductListActivity"


def compact(text):
    return re.sub(r"\s+", "", text).casefold()


def parts(text):
    return [re.sub(r"版本$", "版", compact(p)) for p in re.split("[,，、/＋+]", text) if compact(p)]


def option_name(value, keyword):
    # 仅移除搜索词已经明确指定的型号和可识别的颜色，不移除加配信息。
    clean = re.sub(r"[（(][一-鿿]{0,3}[白黑灰蓝粉绿紫红金银][色]?[）)]$", "", value)
    if clean == "标准套装" and "pocket4p" in compact(keyword):
        return "标准版"
    found = re.fullmatch(r"([a-z0-9.-]*[0-9][a-z0-9.-]*)(标准版本?)", clean)
    if found and compact(keyword).endswith(found[1]):
        return "标准版"
    return re.sub("版本$", "版", clean)


def matches(target, actual, keyword=""):
    selected = parts(actual)
    if selected and selected[-1] == "1件":
        selected.pop()
    wanted = parts(target)
    if wanted and wanted[-1] == "1件":
        wanted.pop()
    selected = [x if x in wanted else option_name(x, keyword) for x in selected]
    if wanted == ["标准版"] and sorted(selected) == sorted(["标准版", "官方标配"]):
        return True
    return bool(wanted) and sorted(wanted) == sorted(selected)


def model_matches(keyword, title):
    keyword = re.sub(r"(?<=[一-鿿])(?=[A-Za-z])", " ", keyword)
    return all(re.search(re.escape(word) + (r"(?![a-z0-9])" if any(c.isdigit() for c in word) else ""), compact(title))
               for word in keyword.casefold().split())


def screen(timeout, page):
    require(timeout, page)
    with capture(timeout) as image:
        return read_lines(image), image.size


def tap(timeout, page, row, size):
    x, y, w, h = row["box"]
    require(timeout, page)
    adb(timeout, "shell", "input", "tap", str(round((x + w / 2) * size[0])), str(round((y + h / 2) * size[1])))
    time.sleep(1)


def sort_sales(timeout):
    time.sleep(1)
    rows, size = screen(timeout, LIST)
    labels = [r for r in rows if compact(r["text"]) == "销量" and .06 < r["box"][1] < .55
              and any(abs(other["box"][1] - r["box"][1]) < .025 and re.search("综合|筛选|价格", other["text"])
                      for other in rows)]
    if len(labels) != 1:
        raise CaptureError("未找到唯一的销量排序按钮，已停止")
    tap(timeout, LIST, labels[0], size)
    require(timeout, LIST)
    return size


def next_screen(timeout, size):
    require(timeout, LIST)
    w, h = size
    adb(timeout, "shell", "input", "swipe", str(w // 2), str(int(h * .78)), str(w // 2), str(int(h * .37)), "650")
    time.sleep(1)


def configure(timeout, keyword, target):
    close_panel(timeout)
    info, _ = detail(timeout)
    if not info["title"]:
        raise CaptureError("未读到商品标题")
    if not model_matches(keyword, info["title"]):
        raise CaptureError("商品标题与关键词不符")
    if matches(target, info["variant"], keyword):
        return
    if all(choice in parts(info["variant"]) for choice in parts(target)):
        raise CaptureError("实际已选：" + info["variant"] + "，含其他配置")
    collect(timeout, choose=True)
    time.sleep(.8)
    page = "ProductDetailActivity"
    try:
        for choice in parts(target):
            if choice in parts(info["variant"]):
                continue
            if not panel_visible(timeout):
                raise CaptureError("未打开套餐选项，已停止切换")
            rows, size = screen(timeout, page)
            options = [r for r in rows if option_name(compact(r["text"]), keyword) == choice and .25 < r["box"][1] < .88
                       and re.search(r"版|套装|标配|套餐", r["text"]) and not re.search("购买|支付|下单|加入|确认", r["text"])]
            if len(options) != 1:
                raise CaptureError("没有唯一可见套餐选项")
            tap(timeout, page, options[0], size)
    finally:
        close_panel(timeout)
    updated, _ = detail(timeout)
    if not matches(target, updated["variant"], keyword):
        raise CaptureError("切换后实际已选：" + updated["variant"])


def panel_visible(timeout):
    require(timeout)
    return any("mCurrentFocus=" in line and "ProductDetailActivity type=2" in line
               for line in adb(timeout, "shell", "dumpsys", "window").decode(errors="replace").splitlines())


def close_panel(timeout):
    if panel_visible(timeout):
        adb(timeout, "shell", "input", "keyevent", "BACK")
        time.sleep(.8)
