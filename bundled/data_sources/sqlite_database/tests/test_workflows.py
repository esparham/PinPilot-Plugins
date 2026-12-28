from backend.runtime import service as main

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_sqlite_database_actions_and_workflow_persistence(self):
        source = self.device("sqlite_database", options={"storage_key": "test-db"})
        panel = main.manager.definition(source).panels["source"]
        response = self.client.get(panel)
        self.assertEqual(response.status_code, 200)
        self.assertIn("sandbox allow-scripts", response.headers["Content-Security-Policy"])
        self.assertIn("'wasm-unsafe-eval'", response.headers["Content-Security-Policy"])
        self.assertNotIn("'unsafe-eval'", response.headers["Content-Security-Policy"])
        self.assertIn("media-src 'self'", response.headers["Content-Security-Policy"])
        self.assertIn('src="/plugin-ui/v1/panels/pinpilot-sqlite-database/index.panel.js"', response.text)
        self.assertNotIn("<form", response.text)
        self.assertNotIn("autofocus", response.text)
        draft = {"name": "Save reading", "steps": [
            {"id": "start", "kind": "trigger", "capability": "manual"},
            {"id": "reading", "kind": "fields", "after": "start", "inputs": {"temperature": 23}},
            {"id": "save", "kind": "action", "after": "reading", "device_id": source, "capability": "insert",
             "inputs": {"collection": "sensors", "value": {"$ref": {"step": "reading", "path": ["result"]}}}},
            {"id": "query", "kind": "action", "after": "save", "device_id": source, "capability": "query",
             "inputs": {"collection": "sensors", "field": "temperature", "comparison": "gte", "filter_value": 20}},
        ]}
        test = self.request("POST", "workflows/test", json={"draft": draft, "mode": "workflow"})
        self.assertEqual(test["status"], "succeeded", test)
        self.assertFalse((self.folder / "databases" / "test-db").exists())

        workflow = self.request("POST", "workflows", json=draft)
        path = f"workflows/{workflow['id']}"
        self.request("POST", path + "/publish", json={"revision": workflow["revision"]})
        self.request("POST", path + "/run")
        query = self.request("GET", path + "/runs")[0]["steps"]["query"]["output"]["result"]
        row, = query["rows"]
        self.assertEqual(row["value"], {"temperature": 23})

        backup = self.action(source, "backup")["action_result"]["backup"]
        added = self.action(source, "insert", collection="sensors", value={"temperature": "23"})["action_result"]
        numeric = self.action(source, "query", collection="sensors", field="temperature",
                              filter_value=23)["action_result"]
        self.assertEqual([item["id"] for item in numeric["rows"]], [row["id"]])
        first = self.action(source, "query", collection="sensors", limit=1)["action_result"]
        self.assertEqual(first["rows"][0]["id"], added["id"])
        second = self.action(source, "query", collection="sensors", before=first["next_cursor"])["action_result"]
        self.assertEqual(second, {"rows": [row], "next_cursor": None})

        updated = self.action(source, "update", collection="sensors", id=row["id"],
                              version=row["version"], value=None)["action_result"]["record"]
        self.assertIsNone(updated["value"])
        stale = self.client.post(f"/api/devices/{source}/actions", json={
            "action": "delete", "parameters": {"collection": "sensors", "id": row["id"], "version": row["version"]},
        })
        self.assertEqual(stale.status_code, 422)
        self.action(source, "delete", collection="sensors", id=row["id"], version=updated["version"])

        safety = self.action(source, "restore", name=backup)["action_result"]["backup"]
        self.assertEqual(self.action(source, "query", collection="sensors")["action_result"]["rows"], [row])
        self.action(source, "restore", name=safety)
        self.assertEqual(self.action(source, "query", collection="sensors")["action_result"]["rows"], [added["record"]])

    def test_sqlite_backup_removal_keeps_records_and_other_backups(self):
        source = self.device("sqlite_database", options={"storage_key": "test-db"})
        record = self.action(source, "insert", collection="sensors", value=23)["action_result"]["record"]
        backup = self.action(source, "backup")["action_result"]["backup"]
        other = self.action(source, "backup")["action_result"]["backup"]
        folder = self.folder / "databases" / "test-db"

        self.assertEqual(self.action(source, "remove_backup", name=backup)["action_result"], {"backup": backup})
        self.assertFalse((folder / "backups" / backup).exists())
        self.assertEqual(self.action(source, "list_backups")["action_result"]["backups"], [other])
        self.assertEqual(self.action(source, "query", collection="sensors")["action_result"]["rows"], [record])

        for name in (backup, "../records.sqlite3", "../backups/" + other, "records.sqlite3"):
            with self.subTest(name=name):
                response = self.client.post(f"/api/devices/{source}/actions", json={
                    "action": "remove_backup", "parameters": {"name": name},
                })
                self.assertEqual(response.status_code, 422)
                self.assertIn("Choose an existing backup", response.json()["detail"])
        self.assertTrue((folder / "records.sqlite3").is_file())
        self.assertTrue((folder / "backups" / other).is_file())
