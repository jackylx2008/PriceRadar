import json
import runpy
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch


class EntryPointTests(unittest.TestCase):
    @patch("logging_config.setup_logger")
    @patch("webbrowser.open")
    def test_launch_workbench(self, browser, logger):
        script = Path(__file__).resolve().parents[1] / "price-radar.py"
        serve = ThreadingHTTPServer.serve_forever

        def check_server(server):
            browser.assert_called_once_with(f"http://{server.host}/")
            thread = Thread(target=serve, args=(server, 0.01))
            thread.start()
            client = HTTPConnection(server.host, timeout=3)
            try:
                client.request("GET", "/")
                page = client.getresponse()
                self.assertEqual(page.status, 200)
                self.assertIn(b"PriceRadar", page.read())
                headers = {"Content-Type": "application/json", "Origin": f"http://{server.host}"}
                client.request("POST", "/api/history", b"{}", headers)
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(json.load(response), {"rows": []})
            finally:
                client.close()
                server.shutdown()
                thread.join()

        with TemporaryDirectory() as folder:
            config = {
                "app": {"log_level": "INFO"},
                "flows": {
                    "workbench": {"port": 0, "database": str(Path(folder) / "demo.sqlite3"), "comparison_pages": 8},
                    "capture_android": {"timeout_seconds": 15, "ocr_min_confidence": 0.5},
                },
            }
            with patch("yaml.safe_load", return_value=config), patch.object(ThreadingHTTPServer, "serve_forever", check_server):
                runpy.run_path(str(script), run_name="__main__")
