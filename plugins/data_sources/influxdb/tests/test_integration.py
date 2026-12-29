from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from queue import Queue
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from tests.api import MockApiTestCase


class InfluxDBAPI(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/health" else 404)
        self.end_headers()
        self.wfile.write(b'{"status":"pass"}')

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.server.writes.put((self.path, body, self.headers["Authorization"]))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *_):
        pass


class InfluxDBIntegration(MockApiTestCase):
    def test_write_from_workflow_with_typed_line_protocol(self):
        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), InfluxDBAPI))
        server.writes = Queue()
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        device = self.device("influxdb", options={
            "url": f"http://127.0.0.1:{server.server_port}", "token": "local-fixture-token",
            "organization": "My Org", "bucket": "room metrics",
        })
        self.assertEqual(self.action(device, "check_health")["action_result"], {"ok": True})
        workflow = self.workflow({"capability": "__schedule", "inputs": {
            "mode": "interval", "amount": 1, "unit": "seconds",
        }}, {"device_id": device, "capability": "write_point", "inputs": {
            "measurement": "room air", "fields": {"temperature": 22, "count": 3, "active": True, "note": 'say "hi"'},
            "decimal_fields": ["temperature"], "tags": {"room name": "my=room"},
            "timestamp": "1970-01-01T01:00:00.123456+01:00",
        }})
        path, point, auth = server.writes.get(timeout=5)
        self.request("POST", f"workflows/{workflow['id']}/pause")
        self.assertEqual(urlsplit(path).path, "/api/v2/write")
        self.assertEqual(parse_qs(urlsplit(path).query),
                         {"org": ["My Org"], "bucket": ["room metrics"], "precision": ["us"]})
        self.assertEqual(auth, "Token local-fixture-token")
        self.assertEqual(point, r'room\ air,room\ name=my\=room active=true,count=3i,note="say \"hi\"",temperature=22.0 123456')
        response = self.client.post(f"/api/devices/{device}/actions", json={
            "action": "write_point", "parameters": {"measurement": "bad\nmeasurement", "fields": {"x": 1}},
        })
        self.assertGreaterEqual(response.status_code, 400)
