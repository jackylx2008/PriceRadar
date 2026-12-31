"""检查 USB 安卓手机能否截图，仅输出尺寸。"""

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from flows.modules.android import CaptureError
from flows.workflows.capture_android_flow import run
from logging_config import configure_utf8_stdio, setup_logger


def main():
    configure_utf8_stdio()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ocr", action="store_true", help="使用 Apple Vision 提取人民币候选金额")
    args = parser.parse_args()
    try:
        config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
        timeout = config["flows"]["capture_android"]["timeout_seconds"]
        if type(timeout) is not int or not 1 <= timeout <= 300:
            parser.error("timeout_seconds 必须为 1 至 300 的整数")
        threshold = config["flows"]["capture_android"]["ocr_min_confidence"] if args.ocr else None
        if args.ocr and (type(threshold) not in (float, int) or not 0 <= threshold <= 1):
            parser.error("ocr_min_confidence 必须在 0 到 1 之间")
        logger = setup_logger(config["app"]["log_level"], entry_name="capture_android")
    except (OSError, TypeError, KeyError, ValueError, yaml.YAMLError):
        parser.error("请检查 config.yaml 及日志目录权限")
    try:
        result = run(timeout, threshold)
    except CaptureError as exc:
        logger.error("%s", exc)
        return 1
    logger.info("截图检查成功")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
