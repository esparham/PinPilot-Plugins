import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.security.auth import require_user
from backend.security.credentials import router
from backend.storage.db import connect, initialize_database
from backend.plugins.data_sources.http_json.request import request_sample


class PluginTests(unittest.TestCase):
    def test_model_discovery_is_authenticated_and_uses_provider_catalogs(self):
        from backend.main import api

        with tempfile.TemporaryDirectory() as folder, patch.dict("os.environ", {
            "PINPILOT_DB_PATH": str(Path(folder) / "pinpilot.db"), "PINPILOT_SECRET_KEY": "test-key",
        }):
            initialize_database()
            client = TestClient(api)
            endpoint = "/api/sources/ai/models"
            self.assertEqual(client.post(endpoint, json={"provider": "google"}).status_code, 401)
            with patch.dict(api.dependency_overrides, {require_user: lambda: None}):
                key = "test-provider-key"
                item = client.post("/api/credentials", json={"name": "Model key", "secret": key}).json()
                transport_client = httpx.Client

                def catalog(request):
                    self.assertEqual(request.method, "GET")
                    if request.url.host == "generativelanguage.googleapis.com":
                        self.assertEqual(request.headers["x-goog-api-key"], key)
                        self.assertEqual(request.url.path, "/v1beta/models")
                        if request.url.params.get("pageToken"):
                            self.assertEqual(request.url.params["pageToken"], "next")
                            return httpx.Response(200, json={"models": [
                                {"name": "models/gemini-a", "supportedGenerationMethods": ["generateContent"]},
                            ]})
                        return httpx.Response(200, json={"models": [
                            {"name": "models/gemini-embedding", "supportedGenerationMethods": ["embedContent"]},
                            {"name": "models/gemini-z", "supportedGenerationMethods": ["generateContent"]},
                        ], "nextPageToken": "next"})
                    if request.url.host == "api.anthropic.com":
                        self.assertEqual(request.headers["x-api-key"], key)
                        self.assertEqual(request.headers["anthropic-version"], "2023-06-01")
                        if request.url.params.get("after_id") == "claude-z":
                            return httpx.Response(200, json={"data": [{"id": "claude-a"}], "has_more": False})
                        return httpx.Response(200, json={"data": [{"id": "claude-z"}], "has_more": True, "last_id": "claude-z"})
                    if request.url.host == "localhost":
                        self.assertEqual(request.url.path, "/custom/v1/models")
                        self.assertNotIn("Authorization", request.headers)
                    else:
                        self.assertEqual(request.headers["Authorization"], f"Bearer {key}")
                    return httpx.Response(200, json={"data": [{"id": "fixture"}, {"id": key}]})

                with patch.object(httpx, "Client", side_effect=lambda **kwargs: transport_client(
                    **kwargs, transport=httpx.MockTransport(catalog),
                )):
                    for provider, expected in {
                        "google": ["gemini-a", "gemini-z"],
                        "anthropic": ["claude-a", "claude-z"],
                        "openai": ["[redacted]", "fixture"],
                        "openrouter": ["[redacted]", "fixture"],
                    }.items():
                        with self.subTest(provider=provider):
                            response = client.post(endpoint, json={"provider": provider, "credential_id": item["id"]})
                            self.assertEqual(response.status_code, 200, response.text)
                            self.assertEqual(response.json(), expected)
                            self.assertNotIn(key, response.text)
                    local = client.post(endpoint, json={"provider": "local", "base_url": "http://localhost/custom/v1/"})
                    self.assertEqual(local.status_code, 200, local.text)
                    self.assertIn("fixture", local.json())
                    self.assertEqual(client.post(endpoint, json={"provider": "openai"}).status_code, 422)

    def test_saved_credential_is_encrypted_rotated_and_redacted(self):
        from backend.plugins.data_sources.ai.plugin import AiSource

        app = FastAPI()
        app.include_router(router)
        with tempfile.TemporaryDirectory() as folder, patch.dict("os.environ", {
            "PINPILOT_DB_PATH": str(Path(folder) / "pinpilot.db"), "PINPILOT_SECRET_KEY": "test-key",
        }):
            initialize_database()
            client = TestClient(app)
            self.assertEqual(client.get("/api/credentials").status_code, 401)
            app.dependency_overrides[require_user] = lambda: None
            key = r"test-key\initial"
            invalid = client.post("/api/credentials", json={"name": "", "secret": key})
            self.assertEqual(invalid.status_code, 422)
            self.assertNotIn(key, invalid.text)
            response = client.post("/api/credentials", json={"name": "Model key", "secret": key})
            self.assertEqual(response.status_code, 201)
            item = response.json()
            self.assertEqual(client.get("/api/credentials").json(), [item])
            self.assertNotIn(key, response.text)
            with closing(connect()) as db:
                self.assertNotIn(key.encode(), db.execute("SELECT value FROM credentials").fetchone()[0])

            source = AiSource({"provider": "local", "model": "fixture", "credential_id": item["id"]})
            base_url = "https://example.test/data"
            transport_client = httpx.Client
            captured = []

            def provider(request):
                captured.append(request)
                result = json.dumps({"answer": 42, "echo": request.headers.get("Authorization")})
                return httpx.Response(200, json={"choices": [{"message": {"content": result}}]})

            with patch.object(httpx, "Client", side_effect=lambda **kwargs: transport_client(
                **kwargs, transport=httpx.MockTransport(provider),
            )):
                self.assertEqual(source.pinpilot_action("generate", {"prompt": "Summarize"})["json"],
                                 {"answer": 42, "echo": "Bearer [redacted]"})
                key = "test-key-rotated"
                rotated = client.put(f"/api/credentials/{item['id']}", json={"name": "Renamed", "secret": key})
                self.assertEqual(rotated.json()["id"], item["id"])
                request_sample({"url": base_url, "auth_type": "api_key", "credential_id": item["id"]})
                self.assertEqual(captured[-1].headers["X-API-Key"], key)
                basic = request_sample({"url": base_url, "auth_type": "basic", "username": "fixture",
                                        "credential_id": item["id"]})
                auth = captured[-1].headers["Authorization"]
                self.assertTrue(auth.startswith("Basic "))
                self.assertNotIn(auth, str(basic))
                request_sample({"url": base_url, "auth_type": "bearer", "credential_id": item["id"]},
                               {"url": "https://other.test/data"})
                self.assertNotIn("Authorization", captured[-1].headers)
                override = "override-test-token"
                response = request_sample({"url": base_url, "auth_type": "bearer", "credential_id": item["id"]},
                                          {"bearer_token": override})
                self.assertEqual(captured[-1].headers["Authorization"], f"Bearer {override}")
                self.assertNotIn(override, str(response))
                self.assertEqual(client.delete(f"/api/credentials/{item['id']}").status_code, 204)
                with self.assertRaisesRegex(ValueError, "Saved credential is missing"):
                    source.pinpilot_action("generate", {"prompt": "Summarize"})

    def test_provider_payloads_and_parsing(self):
        # Plugin discovery can reload this module between tests.
        from backend.plugins.data_sources.ai.plugin import AiSource

        cases = {
            "openai": ("https://api.openai.com", "bearer", None, {"choices": [{"message": {"content": "OK"}}]}),
            "anthropic": ("https://api.anthropic.com", "api_key", "x-api-key",
                          {"content": [{"type": "text", "text": "OK"}]}),
            "google": ("https://generativelanguage.googleapis.com", "api_key", "x-goog-api-key",
                       {"candidates": [{"content": {"parts": [{"text": "OK"}]}}]}),
            "openrouter": ("https://openrouter.ai", "bearer", None, {"choices": [{"message": {"content": "OK"}}]}),
        }
        for provider, (host, auth, header, response) in cases.items():
            with self.subTest(provider=provider), patch(
                "backend.plugins.data_sources.ai.plugin.request_sample", return_value={"ok": True, "data": response},
            ) as request:
                source = AiSource({"provider": provider, "model": "fixture", "credential_id": "id"})
                result = source.pinpilot_action("generate", {"prompt": "Summarize", "context": {"value": 4}})
                self.assertEqual(result, {"text": "OK", "json": None, "model": "fixture"})
                options = request.call_args.args[0]
                self.assertTrue(options["url"].startswith(host + "/"))
                self.assertEqual(options["auth_type"], auth)
                self.assertEqual(options.get("api_key_name"), header)
                self.assertIn("value", json.dumps(options["body_json"]))
