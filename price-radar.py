#!/usr/bin/env python3
"""启动 PriceRadar 本机网页工作台。"""

import json
import sqlite3
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

import yaml

from flows.modules.android import CaptureError
from flows.workflows.workbench import Workbench
from logging_config import setup_logger

ROOT = Path(__file__).resolve().parent


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # 请求可能含有个人查询信息，不写入访问日志。
        pass

    def reply(self, body, status=200):
        html = isinstance(body, bytes)
        payload = body if html else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host or self.path != "/":
            return self.reply({}, 404)
        self.reply((ROOT / "flows" / "workbench.html").read_bytes())

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host or self.headers.get("Origin") != "http://" + self.server.host
                or self.headers.get("Content-Type") != "application/json" or not self.path.startswith("/api/")):
            return self.reply({}, 403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 16384:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError
            with self.server.lock:
                result = self.server.app.handle(self.path[5:], data)
        except (ValueError, CaptureError) as exc:
            return self.reply({"error": str(exc) or "请求格式错误"}, 400)
        except (OSError, sqlite3.Error):
            return self.reply({"error": "无法访问本机记录，请检查数据库目录权限"}, 500)
        self.reply(result)


def main():
    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    logger = setup_logger(config["app"]["log_level"], entry_name="workbench")
    settings = config["flows"]["workbench"]
    phone = config["flows"]["capture_android"]
    with ThreadingHTTPServer(("127.0.0.1", settings["port"]), Handler) as server:
        server.host = f"127.0.0.1:{server.server_port}"
        server.lock = Lock()
        server.app = Workbench(
            ROOT / settings["database"], phone["timeout_seconds"],
            phone["ocr_min_confidence"], settings["comparison_pages"],
        )
        url = f"http://{server.host}/"
        logger.info("PriceRadar %s", url)
        webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            logger.info("已停止")


if __name__ == "__main__":
    main()
