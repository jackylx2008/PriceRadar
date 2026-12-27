"""京东 PLUS 结算快照核验工具

从根目录 config.yaml 读取日志级别和默认输入路径。不需要账号或联网。
可选参数 --input 指定一个本地 JSON 文件，覆盖配置中的默认路径。
示例命令：python -m flows.verify_jd --input tests/fixtures/jd_demo.json
控制台输出核验结果；logs/verify_jd.log 仅记录运行状态，不记录金额或原文。
"""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from flows.workflows.verify_jd_flow import InvalidSnapshot, run
from logging_config import configure_utf8_stdio, setup_logger


def main() -> int:
    configure_utf8_stdio()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, help="指定脱敏结算快照")
    args = parser.parse_args()
    try:
        config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
        path = args.input or ROOT / config["flows"]["verify_jd"]["input_path"]
        logger = setup_logger(config["app"]["log_level"], entry_name="verify_jd")
    except (OSError, TypeError, KeyError, ValueError, yaml.YAMLError):
        parser.error("请检查 config.yaml 的配置及日志目录权限")

    try:
        result = run(path)
    except InvalidSnapshot as exc:
        logger.error("输入无效：%s", exc)
        return 2
    logger.info("京东结算快照核验结果：%s", result.status)
    print(json.dumps(asdict(result), ensure_ascii=False))
    return 0 if result.status == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())
