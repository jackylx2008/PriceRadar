"""京东 App 搜索和只读识别。"""

import json
import re
import time
from urllib.parse import quote

from flows.modules.android import CaptureError, adb, capture, check_screen
from flows.modules.price_ocr import candidates, read_lines

PACKAGE = "com.jingdong.app.mall"


def focus(timeout):
    windows = adb(timeout, "shell", "dumpsys", "window").decode(errors="replace")
    for line in windows.splitlines():
        if "mCurrentFocus=" in line and PACKAGE + "/" in line:
            return line.split(PACKAGE + "/", 1)[1].split()[0]
    raise CaptureError("请在手机上打开京东，关闭浮窗后重试")


def search(keyword, timeout):
    check_screen(timeout)
    params = {"category": "jump", "des": "search", "keyWord": keyword}
    url = "openapp.jdmobile://virtual?params=" + quote(json.dumps(params, ensure_ascii=False), safe="")
    result = adb(timeout, "shell", "am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", url, "-p", PACKAGE)
    if b"Error" in result:
        raise CaptureError("无法启动京东，请确认手机已安装京东")
    submitted = False
    for _ in range(12):
        time.sleep(0.4)
        try:
            page = focus(timeout)
            if page.endswith(".ProductListActivity"):
                return True
            if not submitted and page.endswith(".SearchActivity"):
                time.sleep(0.6)
                if focus(timeout) == page:
                    adb(timeout, "shell", "input", "keyevent", "KEYCODE_ENTER")
                    submitted = True
        except CaptureError:
            continue
    return False


def inspect_page(timeout, threshold):
    activity = focus(timeout)
    with capture(timeout) as frame:
        if focus(timeout) != activity:
            raise CaptureError("页面已切换，请等页面稳定后重试")
        rows = read_lines(frame)
    numbers = set()
    for row in rows:
        numbers.update(re.findall(r"商品编号\s*[:：]?\s*([0-9]{6,20})(?!\d)", row["text"]))
    return {"prices": sorted({p["amount_fen"] for p in candidates(rows, threshold)}),
            "sku": numbers.pop() if len(numbers) == 1 else ""}
