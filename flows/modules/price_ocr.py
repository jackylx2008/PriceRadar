"""macOS 本地识别，仅返回带人民币符号的候选金额。"""

import json
import re
import subprocess
import sys
from io import BytesIO
from pathlib import Path

from flows.modules.android import CaptureError

PRICE = re.compile(r"[¥￥]\s*([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.([0-9]{1,2}))?(?![0-9.,%％])")


def candidates(rows, threshold):
    prices = []
    for row in rows:
        if row["confidence"] < threshold:
            continue
        for match in PRICE.finditer(row["text"]):
            yuan, fraction = match.groups()
            fen = int(yuan.replace(",", "")) * 100 + int((fraction or "").ljust(2, "0"))
            if fen:
                prices.append({"amount_fen": fen, "confidence": row["confidence"], "line_box": row["box"]})
    return prices


def read_lines(frame):
    if sys.platform != "darwin":
        raise CaptureError("本地 OCR 需要 macOS 和 Apple Vision")
    image = BytesIO()
    frame.save(image, format="PNG")
    try:
        result = subprocess.run(
            ["swift", str(Path(__file__).with_name("vision.swift"))],
            input=image.getvalue(), capture_output=True, timeout=60, check=True,
        )
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        raise CaptureError("本地 OCR 失败，请检查 Swift 命令行工具和 Vision 支持") from None


def recognize(frame, threshold):
    return candidates(read_lines(frame), threshold)
