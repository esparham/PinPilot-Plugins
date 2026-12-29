from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from queue import Queue
import shutil
from threading import Thread
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from backend.plugins import v2
from tests.api import MockApiTestCase


class GoogleAPI(BaseHTTPRequestHandler):
    def reply(self, body):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        self.server.calls.put((self.path, None, self.headers["Authorization"]))
        self.reply({"range": "My Sheet!A1:C1", "values": [[22.5, False, "hello"]]})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/token":
            self.server.calls.put((self.path, parse_qs(body.decode()), None))
            self.reply({"access_token": "fixture-access", "expires_in": 3600})
        else:
            self.server.calls.put((self.path, json.loads(body), self.headers["Authorization"]))
            self.reply({"updates": {"updatedRange": "My Sheet!A2:C2", "updatedRows": 1}})

    def log_message(self, *_):
        pass


class GoogleSheetsIntegration(MockApiTestCase):
    def test_oauth_read_and_workflow_append(self):
        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), GoogleAPI))
        server.calls = Queue()
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        # Load the unmodified worker implementation with local endpoints in the worker subprocess.
        source = Path(__file__).resolve().parents[1]
        fixture = self.folder / "google-fixture"
        shutil.copytree(source, fixture, ignore=shutil.ignore_patterns("tests", "__pycache__"))
        (fixture / "entry.py").write_text(
            "import plugin\n"
            f"plugin.TOKEN_URL = {base + '/token'!r}\n"
            f"plugin.SHEETS_URL = {base + '/v4/spreadsheets'!r}\n"
            "open_device = plugin.open_device\n"
        )
        manifest_path = fixture / "plugin.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["entry"] = "entry.py"
        manifest_path.write_text(json.dumps(manifest))
        package = v2.Package(fixture)
        self.addCleanup(package.close)
        self.enterContext(patch.dict(v2.KINDS, {"google_sheets": package}))
        device = self.device("google_sheets", options={
            "spreadsheet_id": "fixture_sheet", "client_id": "fixture-client",
            "client_secret": "fixture-secret", "refresh_token": "fixture-refresh",
        })
        public = next(item for item in self.request("GET", "devices") if item["id"] == device)
        self.assertNotIn("refresh_token", public["options"])
        self.assertNotIn("client_secret", public["options"])
        area = "'My Sheet'!A1:C1"
        self.publish_workflow(device, "completed_read_rows", device, "append_row",
                              {"range": area, "values": [22.5, False, "=literal"]}, ("row_count", 1))
        reading = self.action(device, "read_rows", range=area)["action_result"]
        self.assertEqual(reading["rows"], [[22.5, False, "hello"]])
        self.assertEqual(server.calls.get(timeout=5), ("/token", {
            "client_id": ["fixture-client"], "client_secret": ["fixture-secret"],
            "refresh_token": ["fixture-refresh"], "grant_type": ["refresh_token"],
        }, None))
        read, data, auth = server.calls.get(timeout=5)
        self.assertEqual(auth, "Bearer fixture-access")
        self.assertIsNone(data)
        self.assertIn("/fixture_sheet/values/%27My%20Sheet%27%21A1%3AC1", read)
        path, data, auth = server.calls.get(timeout=5)
        self.assertEqual(auth, "Bearer fixture-access")
        self.assertTrue(urlsplit(path).path.endswith(":append"))
        self.assertEqual(parse_qs(urlsplit(path).query), {"valueInputOption": ["RAW"], "insertDataOption": ["INSERT_ROWS"]})
        self.assertEqual(data, {"values": [[22.5, False, "=literal"]]})
