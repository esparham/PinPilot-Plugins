from backend.runtime import service as main
from http.server import ThreadingHTTPServer
from queue import Queue
from tests.http import FixtureHTTP
from unittest.mock import patch
from urllib.parse import parse_qs
from urllib.parse import urlsplit
import json
import threading
import time

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_device_history_records_http_requests_and_file_writes(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), FixtureHTTP) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                url = f"http://127.0.0.1:{server.server_port}"
                source = self.device("http_json_source", options={
                    "url": url, "interval_seconds": 0,
                    "fields": [{"name": "count", "path": "$.other", "type": "integer"}],
                })
                mapped = f"sensors/{source}/count/history"
                status = f"sensors/{source}/status_code/history"
                for path in (mapped, status):
                    self.assertEqual(self.request("PUT", path, json={"enabled": True})["mode"], "published")
                self.action(source, "request")
                response = self.client.post(f"/api/devices/{source}/actions", json={
                    "action": "request", "parameters": {"url": url + "/unavailable"},
                })
                self.assertEqual(response.status_code, 422)
                self.assertEqual([sample["value"] for sample in self.request("GET", status)["samples"]], [200, 503])
                self.assertEqual([sample["value"] for sample in self.request("GET", mapped)["samples"]], [42, 42])

            finally:
                server.shutdown()

        logger = self.device("file_logger", options={
            "path": str(self.folder / "history.log"), "template": "{message}",
        })
        history = f"sensors/{logger}/last_line/history"
        self.assertEqual(self.request("PUT", history, json={"enabled": True})["mode"], "published")
        self.assertEqual(self.request("GET", history)["samples"], [])
        at = time.time() - 0.1
        record = main.record_published_reading
        with patch.object(main, "record_published_reading", side_effect=lambda device, values, _: record(device, values, at)):
            self.action(logger, "log", message="same line")
            self.action(logger, "log", message="same line")
        self.action(logger, "clear")
        self.request("PUT", history, json={"enabled": False})
        self.action(logger, "log", message="disabled")
        samples = self.request("GET", history)["samples"]
        self.assertEqual([(sample["at"], sample["value"]) for sample in samples], [(at, "same line")] * 2)
        self.assertEqual(len({sample["id"] for sample in samples}), 2)

    def test_file_logger_supplies_http_body_query_and_headers(self):
        logger = self.device("file_logger", options={"path": str(self.folder / "log.txt"), "template": "{message}"})
        with ThreadingHTTPServer(("127.0.0.1", 0), FixtureHTTP) as server:
            server.requests = Queue()
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                origin = f"http://127.0.0.1:{server.server_port}"
                url = f"{origin}/configured"
                target_id = self.device("http_json_source", options={
                    "url": url, "method": "POST", "interval_seconds": 0, "query_json": '{"saved":"yes"}',
                    "headers_json": '{"X-Saved":"yes"}', "body_json": '{"saved":true}',
                })
                binding = self.event_value("last_line")
                self.publish_workflow(logger, "value_changed", target_id, "request", {
                    "url": binding, "body": {"message": binding, "source": "file"},
                    "query": {"tag": binding}, "headers": {"X-Trigger": binding},
                })
                message = f"{origin}/from-trigger?tag=replace-me&embedded=keep"
                self.wait_for(lambda: "last_line" in main.manager.describe(logger)["ports"])
                self.action(logger, "log", message=message)
                record = server.requests.get(timeout=4)
                request_url = urlsplit(record["url"])
                self.assertEqual(request_url.path, "/from-trigger")
                self.assertEqual(parse_qs(request_url.query), {"embedded": ["keep"], "saved": ["yes"], "tag": [message]})
                self.assertEqual(record["headers"]["X-Trigger"], message)
                self.assertEqual(record["headers"]["X-Saved"], "yes")
                self.assertEqual(json.loads(record["body"]), {"message": message, "source": "file"})
                self.action(target_id, "request", body="plain text")
                record = server.requests.get(timeout=4)
                self.assertEqual(urlsplit(record["url"]).path, "/configured")
                self.assertEqual(record["body"], b"plain text")
                self.action(target_id, "request")
                record = server.requests.get(timeout=4)
                self.assertEqual(json.loads(record["body"]), {"saved": True})
            finally:
                server.shutdown()

    def test_log_action_writes_a_message(self):
        path = self.folder / "log.txt"
        logger = self.device("file_logger", options={"path": str(path), "template": "{message}"})
        self.action(logger, "log", message="worker snapshot")
        self.assertIn("worker snapshot", path.read_text())
