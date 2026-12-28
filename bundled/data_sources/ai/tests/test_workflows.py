from http.server import BaseHTTPRequestHandler
from http.server import ThreadingHTTPServer
from queue import Queue
import json
import threading

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_ai_preview_uses_workflow_prompt_and_context(self):
        class ModelFixture(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.server.prompts.put(body["messages"][-1]["content"])
                response = {"choices": [{"message": {"content": "OK"}}]}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(response).encode())

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), ModelFixture) as server:
            server.prompts = Queue()
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                options = {"provider": "local", "base_url": f"http://127.0.0.1:{server.server_port}/v1",
                           "model": "fixture", "prompt": "Saved default"}
                ident = self.device("ai_source", options=options)
                path = "plugin-packages/preview/ai_source"
                payload = {"instance_id": ident, "options": options}
                self.request("POST", path, json={
                    **payload, "parameters": {"prompt": "From HTTP", "context": {"value": 42}},
                })
                self.assertEqual(server.prompts.get(timeout=2), 'From HTTP\n\nContext (JSON):\n{"value": 42}')
                invalid = self.client.post(f"/api/{path}", json={**payload, "parameters": {"prompt": ""}})
                self.assertEqual(invalid.status_code, 422)
                self.assertTrue(server.prompts.empty())
                self.request("POST", path, json=payload)
                self.assertEqual(server.prompts.get(timeout=2), "Saved default")
            finally:
                server.shutdown()
