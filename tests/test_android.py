import subprocess
import unittest
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from flows.modules.android import CaptureError, adb
from flows.workflows.capture_android_flow import run


def sample(color):
    stream = BytesIO()
    Image.new("RGB", (4, 8), color).save(stream, "PNG")
    return stream.getvalue()


class AndroidTests(unittest.TestCase):
    def test_capture(self):
        ready = [b"mWakefulness=Awake", b"KeyguardServiceDelegate\n showing=false"]
        with patch("flows.modules.android.adb", side_effect=ready + [sample("white")]) as command:
            self.assertEqual(run(10), {"status": "ok", "width": 4, "height": 8})
            command.assert_called_with(10, "exec-out", "screencap", "-p")
        for data in (sample("black"), b"broken", sample("red")[:40]):
            with patch("flows.modules.android.adb", side_effect=ready + [data]):
                with self.assertRaises(CaptureError):
                    run(10)

    def test_stop_before_capture(self):
        for replies in ([b"mWakefulness=Asleep"], [b"mWakefulness=Awake", b"KeyguardServiceDelegate\n showing=true"],
                        [b"mWakefulness=Awake", b"unknown"]):
            with patch("flows.modules.android.adb", side_effect=replies) as command:
                with self.assertRaises(CaptureError):
                    run(10)
                self.assertEqual(command.call_count, len(replies))

    def test_connection_errors(self):
        for error in (FileNotFoundError(), subprocess.TimeoutExpired("adb", 1),
                      subprocess.CalledProcessError(1, "adb", stderr=b"offline"),
                      subprocess.CalledProcessError(1, "adb", stderr=b"unauthorized")):
            with patch("subprocess.run", side_effect=error):
                with self.assertRaises(CaptureError):
                    adb(1, "get-state")
