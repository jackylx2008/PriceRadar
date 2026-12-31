"""一次只允许一个待确认的手机查询。"""

import secrets

from flows.workflows.compare import compare
from datetime import datetime

from flows.modules.jd_offers import collect, stores
from flows.modules.jd_phone import inspect_page, search
from flows.modules.price_history import amount, history, product_url


def field(data, name, limit):
    value = data.get(name)
    if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
        raise ValueError("请完整填写查询及商品信息，检查输入长度")
    return value.strip()


class Workbench:
    def __init__(self, path, timeout, threshold, pages=8):
        self.path, self.timeout, self.threshold = path, timeout, threshold
        self.token = None
        self.pages = pages
        self.batch = None

    def handle(self, action, data):
        if action == "history":
            return {"rows": history(self.path)}
        if action == "compare":
            keyword = field(data, "keyword", 100)
            variant = field(data, "variant", 150)
            self.token = secrets.token_urlsafe()
            self.batch = compare(keyword, variant, self.timeout, self.path, self.pages)
            return {"token": self.token}
        if action == "search":
            self.batch = None
            keyword = field(data, "keyword", 100)
            self.token = None
            queried = datetime.now().astimezone().isoformat(timespec="seconds")
            detected = search(keyword, self.timeout)
            self.token = secrets.token_urlsafe()
            self.options = []
            self.keyword, self.queried = keyword, queried
            return {"token": self.token, "queried": queried, "detected": detected}
        if not self.token or data.get("token") != self.token:
            raise ValueError("查询已结束或已被新查询替换，请重新搜索")
        if self.batch is not None:
            if action != "next":
                raise ValueError("正在自动比价")
            result = next(self.batch, None)
            done = result is None or result["rank"] == 5
            if done:
                self.batch = self.token = None
            return {"result": result, "done": done, "rows": history(self.path)}
        if action == "stores":
            self.options = stores(self.timeout)
            return {"stores": self.options}
        if action == "open":
            index = data.get("index")
            if type(index) is not int or not 0 <= index < len(self.options):
                raise ValueError("请重新读取店铺")
            stores(self.timeout, self.options[index])
            self.options = []
            return {}
        if action in ("choose", "collect"):
            info = collect(self.timeout, action == "choose")
            if info:
                self.queried = info["queried"]
            return info
        if action == "scan":
            return inspect_page(self.timeout, self.threshold)
        if action == "save":
            record = (self.keyword, field(data, "title", 200), product_url(field(data, "url", 2048)),
                      amount(field(data, "price", 15)), self.queried, field(data, "shop", 100), field(data, "variant", 150))
            rows = history(self.path, record)
            self.token = None
            return {"rows": rows}
        raise ValueError("未知操作")
