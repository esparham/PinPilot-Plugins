from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from queue import Queue
from threading import Thread

from backend.runtime import service
from tests.api import MockApiTestCase


class HomeAssistantAPI(BaseHTTPRequestHandler):
    def respond(self, status, payload):
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    def do_GET(self):
        if self.headers.get("Authorization") != "Bearer local-fixture-token":
            self.respond(401, {"message": "unauthorized"})
            return
        entity = {"entity_id": "sensor.room", "state": "22.4",
                  "attributes": {"friendly_name": "Room temperature", "unit_of_measurement": "°C"},
                  "last_updated": "2026-01-15T12:00:00Z"}
        if self.path == "/api/states":
            self.respond(200, [entity])
        else:
            self.respond(200, entity)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.put((self.path, body, self.headers["Authorization"]))
        self.respond(200, [{"entity_id": "light.workshop"}])

    def log_message(self, *_):
        pass


class HomeAssistantIntegration(MockApiTestCase):
    def test_reads_entity_and_controls_light_from_workflow(self):
        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), HomeAssistantAPI))
        server.calls = Queue()
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        device = self.device("home_assistant", options={
            "url": f"http://127.0.0.1:{server.server_port}", "token": "local-fixture-token",
        })
        public = next(item for item in self.request("GET", "devices") if item["id"] == device)
        self.assertNotIn("token", public["options"])
        self.assertEqual(self.action(device, "list_entities")["action_result"]["entities"][0]["name"], "Room temperature")
        self.publish_workflow(device, "completed_read_entity", device, "call_service",
                              {"entity_id": "light.workshop", "service": "light.turn_on", "data": {"brightness": 120}},
                              ("state", "22.4"))
        reading = self.action(device, "read_entity", entity_id="sensor.room")["action_result"]
        self.assertEqual(reading["attributes"]["unit_of_measurement"], "°C")
        self.assertEqual(service.manager.describe(device)["ports"]["state"], "22.4")
        self.assertEqual(server.calls.get(timeout=5), (
            "/api/services/light/turn_on", {"entity_id": "light.workshop", "brightness": 120}, "Bearer local-fixture-token",
        ))
