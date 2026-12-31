"""本机价格记录。"""

import re
import sqlite3
from contextlib import closing
from decimal import Decimal


def product_url(value):
    sku = re.fullmatch(r"[0-9]{6,20}", value)
    if sku:
        return f"https://item.jd.com/{value}.html"
    match = re.search(r"https?://(?:item\.jd\.com/|item\.m\.jd\.com/product/)([0-9]{6,20})\.html(?=[?#\s]|$)", value)
    if match:
        return product_url(match[1])
    short = re.search(r"https?://(u\.jd\.com/[a-zA-Z0-9_-]+|3\.cn/[a-zA-Z0-9_-]+)(?=[?#\s]|$)", value)
    if short:
        return "https://" + short[1]
    raise ValueError("请填写商品编号、京东商品详情链接或京东分享短链")


def amount(value):
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", value) or Decimal(value) <= 0:
        raise ValueError("请填写正数价格，最多两位小数")
    return int(Decimal(value) * 100)


def history(path, record=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS prices (
            id INTEGER PRIMARY KEY, keyword TEXT, title TEXT, url TEXT, fen INTEGER, queried TEXT)""")
        columns = {row["name"] for row in db.execute("PRAGMA table_info(prices)")}
        for name in ("shop", "variant"):
            if name not in columns:
                db.execute(f"ALTER TABLE prices ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
        if record:
            db.execute("INSERT INTO prices(keyword,title,url,fen,queried,shop,variant) VALUES(?,?,?,?,?,?,?)", record)
        return [dict(row) for row in db.execute("SELECT * FROM prices ORDER BY id DESC LIMIT 100")]
