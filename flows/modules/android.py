"""通过唯一的 USB 调试设备读取屏幕。"""

import re
import subprocess
from io import BytesIO

from PIL import Image


class CaptureError(Exception):
    pass


def adb(timeout, *args):
    try:
        return subprocess.run(
            ["adb", "-d", *args], capture_output=True, check=True, timeout=timeout
        ).stdout
    except subprocess.TimeoutExpired:
        raise CaptureError("ADB 超时，请检查 USB 连接") from None
    except subprocess.CalledProcessError as exc:
        if b"unauthorized" in exc.stderr:
            raise CaptureError("请在手机上确认 USB 调试授权") from None
        raise CaptureError("ADB 命令失败，请确认只连接一台在线 USB 调试设备") from None
    except OSError:
        raise CaptureError("无法启动 adb，请检查 Android Platform Tools 和 PATH") from None


def check_screen(timeout):
    power = adb(timeout, "shell", "dumpsys", "power")
    if not re.search(rb"(?m)^\s*mWakefulness=Awake\s*$", power):
        raise CaptureError("请点亮屏幕，当前无法确认手机处于唤醒状态")
    policy = adb(timeout, "shell", "dumpsys", "window", "policy")
    if not re.search(rb"KeyguardServiceDelegate\s+showing=false\b", policy):
        raise CaptureError("请解锁手机，当前无法确认锁屏已解除")


def capture(timeout):
    check_screen(timeout)
    data = adb(timeout, "exec-out", "screencap", "-p")
    try:
        with Image.open(BytesIO(data), formats=["PNG"]) as png:
            png.verify()
        with Image.open(BytesIO(data), formats=["PNG"]) as png:
            frame = png.convert("RGB")
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise CaptureError("截图 PNG 损坏或格式异常") from None
    if not frame.getbbox():
        raise CaptureError("截图全黑，请检查页面是否限制截屏")
    return frame
