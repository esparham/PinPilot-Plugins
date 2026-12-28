from backend.runtime import service as main
from backend.storage.db import connect
from backend.storage.db import initialize_database
from datetime import datetime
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
    def test_http_instances_and_workflow_binding(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), FixtureHTTP) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.shutdown)
            url = f"http://127.0.0.1:{server.server_port}"
            options = {"url": url, "fields": [{"name": "enabled", "path": "$.enabled", "type": "boolean"}],
                       "token": "some-secret-value", "auth_type": "bearer", "interval_seconds": 0}
            source = self.device("http_json_source", options=options)
            other = self.device("http_json_source", name="Other HTTP source", options={"url": url, "interval_seconds": 0, "fields": [{"name": "count", "path": "$.other", "type": "integer"}]})
            led = self.device("led_v2", pins=[18])
            self.publish_workflow(source, "completed_request", led, "set_enabled", {"enabled": self.event_value("enabled")},
                                ("status_code", 200))
            listing = {d["id"]: d for d in self.request("GET", "devices")}
            self.assertNotIn("token", listing[source]["options"])
            self.assertEqual([f["name"] for f in listing[other]["configured_outputs"]], ["selected_value", "status_code", "ok", "error", "count"])
            preview = self.request("POST", "sources/http/preview",
                                   json={"instance_id": source, "options": {"url": url, "fields": options["fields"]}})
            self.assertTrue(preview["data"]["enabled"])
            self.assertFalse(main.manager.describe(led)["value"])
            self.assertEqual(main.manager.describe(source)["ports"], {})
            self.action(source, "request")
            self.wait_for(lambda: main.manager.describe(led)["value"] is True)
            edit = {"name": "HTTP", "kind": "http_json_source", "options": {"url": url, "fields": [], "interval_seconds": 0}}
            self.request("PUT", f"devices/{source}", json=edit)
            with connect() as db:
                config = json.loads(db.execute("SELECT config_json FROM devices WHERE id=?", (source,)).fetchone()[0])
            self.assertEqual(config["options"]["token"], "some-secret-value")
            server.shutdown()

    def test_retired_http_settings_work_with_workflows(self):
        led = self.device("led_v2", pins=[18])
        with ThreadingHTTPServer(("127.0.0.1", 0), FixtureHTTP) as server:
            server.requests = Queue()
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/migrated?embedded=yes"
                old_config = {"pins": [], "options": {
                    "url": url, "method": "POST", "poll_interval_ms": 0, "timeout": 3, "token": "saved",
                    "headers": {"X-Original": "yes"}, "query": {"tag": ["one", "two"]}, "body": "plain text",
                    "mapping": [{"name": "enabled", "path": "/enabled", "type": "boolean"},
                                {"name": "whole", "path": "", "type": "object"}],
                }}
                with connect() as db:
                    db.execute("INSERT INTO devices(id,name,kind,config_json) VALUES(?,?,?,?)",
                               ("old-http", "Saved request", "http_v2", json.dumps(old_config)))
                initialize_database()
                initialize_database()
                with connect() as db:
                    row = db.execute("SELECT kind,config_json FROM devices WHERE id='old-http'").fetchone()
                self.assertEqual(row["kind"], "http_json_source")
                main.manager.add_device("old-http", row["kind"], json.loads(row["config_json"]),
                                        lambda event: main.button_callback("old-http", event))
                self.assertNotIn("http_v2", {device["kind"] for device in self.request("GET", "board")["devices"]})
                self.publish_workflow("old-http", "completed_request", led, "set_enabled",
                                      {"enabled": self.event_value("enabled")}, ("status", 200))
                result = self.action("old-http", "request")["action_result"]
                self.assertEqual(result, {"enabled": True, "status": 200, "whole": {"enabled": True}})
                self.wait_for(lambda: main.manager.describe(led)["value"] is True)
                record = server.requests.get(timeout=4)
                self.assertEqual(record["body"], b"plain text")
                self.assertEqual(record["headers"]["Authorization"], "Bearer saved")
                self.assertEqual(parse_qs(urlsplit(record["url"]).query), {"embedded": ["yes"], "tag": ["one", "two"]})
            finally:
                server.shutdown()

    def test_original_http_retains_configuration_and_publishes_results(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), FixtureHTTP) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                url = f"http://127.0.0.1:{server.server_port}"
                options = {"url": url, "fields": [{"name": "enabled", "path": "$.enabled", "type": "boolean"}],
                           "auth_type": "bearer", "token": "old-saved-token"}
                source = self.device("http_json_source", options=options)
                led = self.device("led_v2", pins=[18])
                self.publish_workflow(source, "completed_request", led, "set_enabled", {"enabled": self.event_value("enabled")})
                preview_options = {k: v for k, v in options.items() if k != "token"}
                preview = self.request("POST", "sources/http/preview", json={"options": preview_options, "instance_id": source})
                self.assertTrue(preview["ports"]["enabled"])
                self.assertFalse(main.manager.describe(led)["value"])
                self.assertTrue(self.action(source, "request")["action_result"]["enabled"])
                self.wait_for(lambda: main.manager.describe(led)["value"] is True)
                listing = next(device for device in self.request("GET", "devices") if device["id"] == source)
                self.assertNotIn("token", listing["options"])
            finally:
                server.shutdown()

    def test_http_request_runs_only_on_explicit_action_or_schedule(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), FixtureHTTP) as server:
            server.requests = Queue()
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                ident = self.device("http_json_source", options={
                    "url": f"http://127.0.0.1:{server.server_port}/read", "method": "POST", "interval_seconds": 0.1,
                })
                self.request("GET", "devices")
                time.sleep(0.35)
                self.assertTrue(server.requests.empty())
                action = self.action(ident, "request", body={"mode": "manual"})
                self.assertEqual(action["execution_output"]["result"], action["action_result"])
                manual = server.requests.get(timeout=2)
                self.assertEqual(json.loads(manual["body"]), {"mode": "manual"})
                self.assertTrue(server.requests.empty())

                draft = self.request("POST", "workflows", json={"name": "Scheduled request", "steps": [
                    {"id": "start", "kind": "trigger", "capability": "__schedule",
                     "inputs": {"mode": "interval", "amount": 1, "unit": "seconds"}},
                    {"id": "request", "kind": "action", "after": "start", "device_id": ident,
                     "capability": "request", "inputs": {"body": {"scheduled_at": {"$ref": {"step": "start", "path": ["payload", "scheduled_at"]}}}}},
                ]})
                self.request("POST", f"workflows/{draft['id']}/publish", json={"revision": draft["revision"]})
                scheduled = server.requests.get(timeout=3)
                datetime.fromisoformat(json.loads(scheduled["body"])["scheduled_at"])
                self.request("POST", f"workflows/{draft['id']}/pause")
            finally:
                server.shutdown()

    def test_workflow_inspects_http_and_keeps_draft_runs_isolated(self):
        logger = self.device("file_logger", options={"path": str(self.folder / "flow.log"), "template": "{message}"})
        led = self.device("led_v2", pins=[18])
        event_led = self.device("led_v2", name="Event LED", pins=[23])
        viewer = self.device("result_viewer")
        with ThreadingHTTPServer(("127.0.0.1", 0), FixtureHTTP) as server:
            server.requests = Queue()
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                target_url = f"http://127.0.0.1:{server.server_port}/workflow"
                http = self.device("http_json_source", workflow_only=True, options={
                    "url": "",
                    "interval_seconds": 0, "method": "POST",
                    "fields": [{"name": "mapped_enabled", "path": "/enabled", "type": "boolean"}],
                    "js_transform": 'function transform(r) { return { display_status: r.enabled ? "enabled" : "disabled" }; }',
                })
                listing = {device["id"]: device for device in self.request("GET", "devices")}
                self.assertTrue(listing[http]["workflow_only"])
                self.assertFalse(listing[viewer]["workflow_only"])
                request = next(action for action in main.manager.definition(http).actions if action["name"] == "request")
                self.assertIn("mapped_enabled", {field["name"] for field in request["result"]})
                self.publish_workflow(http, "completed_request", event_led, "set_enabled", {"enabled": True})

                def output(step, *path):
                    return {"$ref": {"step": step, "path": list(path)}}

                draft = {"name": "Log to HTTP and LED", "steps": [
                    {"id": "log", "kind": "trigger", "device_id": logger, "capability": "value_changed"},
                    {"id": "endpoint", "kind": "fields", "after": "log", "inputs": {"url": target_url}},
                    {"id": "http", "kind": "action", "after": "endpoint", "device_id": http, "capability": "request",
                     "inputs": {"url": output("endpoint", "result", "url"),
                                "bearer_token": output("log", "payload", "last_line"),
                                "body": {"message": output("log", "payload", "last_line")}}},
                    {"id": "if", "kind": "if", "after": "http",
                     "inputs": {"left": output("http", "result", "mapped_enabled"), "right": True}},
                    {"id": "led", "kind": "action", "after": "if", "route": "true", "device_id": led,
                     "capability": "set_enabled", "inputs": {"enabled": True}},
                    {"id": "view", "kind": "action", "after": "http", "device_id": viewer,
                     "capability": "show_result", "inputs": {"value": output("http", "result", "display_status")}},
                ]}
                result = self.request("POST", "workflows/test", json={"draft": draft, "mode": "through",
                                                                       "step_id": "http", "sample": {"last_line": "draft line"}})
                self.assertEqual(result["status"], "succeeded", result)
                result_body = result["steps"]["http"]["output"]
                self.assertEqual(result_body["result"]["response_body"], {"enabled": True})
                record = server.requests.get(timeout=3)
                self.assertEqual(record["url"], "/workflow")
                self.assertEqual(record["headers"]["Authorization"], "Bearer draft line")
                self.assertEqual(json.loads(record["body"]), {"message": "draft line"})
                self.assertEqual(result["steps"]["http"]["inputs"]["bearer_token"], "[redacted]")
                self.assertFalse(main.manager.describe(event_led)["value"])
                self.assertFalse(main.manager.describe(led)["value"])

                draft["pins"] = {"http": result_body}
                result = self.request("POST", "workflows/test", json={"draft": draft, "mode": "workflow"})
                self.assertEqual(result["steps"]["http"]["status"], "pinned")
                self.assertEqual(result["steps"]["view"]["output"]["result"], {"value": "enabled"})
                self.assertTrue(main.manager.describe(led)["value"])
                self.assertTrue(server.requests.empty())

                workflow = self.request("POST", "workflows", json=draft)
                path = f"workflows/{workflow['id']}"
                self.request("POST", path + "/publish", json={"revision": workflow["revision"]})
                next(step for step in draft["steps"] if step["id"] == "led")["inputs"]["enabled"] = False
                self.request("PUT", path, json={**draft, "revision": workflow["revision"]})
                self.action(led, "set_enabled", enabled=False)
                self.wait_for(lambda: "last_line" in main.manager.describe(logger)["ports"])
                self.action(logger, "log", message="live line")
                record = server.requests.get(timeout=3)
                self.assertEqual(record["headers"]["Authorization"], "Bearer live line")
                self.assertEqual(json.loads(record["body"]), {"message": "live line"})
                self.wait_for(lambda: main.manager.describe(led)["value"] is True)
                self.wait_for(lambda: bool(self.request("GET", path + "/runs")))
                history = self.request("GET", path + "/runs")
                self.assertEqual(history[0]["revision"], 1)
                self.assertEqual(history[0]["steps"]["http"]["status"], "succeeded")
                self.assertEqual(history[0]["steps"]["view"]["output"]["result"], {"value": "enabled"})
                self.wait_for(lambda: main.manager.describe(event_led)["value"] is True)
            finally:
                server.shutdown()

    def test_http_response_body_is_scoped_to_action_output(self):
        http = self.device("http_json_source", options={"url": "https://example.invalid", "interval_seconds": 0})
        state = {**main.manager.describe(http), "action_result": {"status_code": 200, "response_body": {"enabled": True}}}
        with patch.object(main, "enqueue_event") as enqueue:
            result = self.client.portal.call(main.publish_action, http, "request", state)
        self.assertEqual(result["response_body"], {"enabled": True})
        enqueue.assert_called_once_with(http, "completed_request", {"status_code": 200}, None, ())
