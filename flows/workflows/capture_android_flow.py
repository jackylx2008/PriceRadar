"""单次截图检查，可选本地识别，不保存画面。"""

from flows.modules.android import capture
from flows.modules.price_ocr import recognize


def run(timeout, threshold=None):
    with capture(timeout) as frame:
        result = {"status": "ok", "width": frame.width, "height": frame.height}
        if threshold is not None:
            prices = recognize(frame, threshold)
            result.update(status="needs_review" if prices else "no_candidates", candidates=prices)
        return result
