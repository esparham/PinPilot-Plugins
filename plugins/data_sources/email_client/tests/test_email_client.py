"""Tests for the marketplace Email Client data source plugin."""

from __future__ import annotations

from datetime import datetime
from email.message import EmailMessage
import os
from pathlib import Path
import tempfile
from queue import Empty, Queue
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from backend import main as application
from backend.runtime import service as main
from backend.security.auth import require_user
from backend.devices.hardware import HardwareManager
from backend.plugins import v2
from tests.support import compile_panel, driver

email_plugin = driver("email_client")
import mail


class RecordingContext:
    def __init__(self):
        self.published = []
        self.emitted = []
        self.status = []

    def publish(self, values):
        self.published.append(dict(values))

    def emit(self, name, payload):
        self.emitted.append((name, dict(payload)))

    def publish_status(self, values):
        self.status.append(dict(values))


class FakeIMAP:
    def __init__(self):
        self.selected = "INBOX"
        self.readonly = True
        self.uid_validity = b"1"
        self.folders = [
            b'(\\HasNoChildren) "/" "INBOX"',
            b'(\\HasNoChildren \\Sent) "/" "Sent"',
            b'(\\HasNoChildren \\Trash) "/" "Trash"',
        ]
        msg1 = EmailMessage()
        msg1["From"] = "Alice <alice@example.com>"
        msg1["To"] = "user@example.com"
        msg1["Subject"] = "Hello PinPilot"
        msg1["Date"] = "Wed, 16 Dec 2026 10:00:00 +0000"
        msg1["Message-ID"] = "<msg1@example.com>"
        msg1.set_content("Plain body text")

        msg2 = EmailMessage()
        msg2["From"] = "Bob <bob@example.com>"
        msg2["To"] = "user@example.com"
        msg2["Subject"] = "Sensor Alert"
        msg2["Date"] = "Wed, 16 Dec 2026 11:00:00 +0000"
        msg2["Message-ID"] = "<msg2@example.com>"
        msg2.set_content("Alert body")
        msg2.add_alternative("<p>Alert <b>HTML</b></p>", subtype="html")

        self.messages = {
            "101": {"flags": {"\\Seen"}, "raw": msg1.as_bytes()},
            "102": {"flags": set(), "raw": msg2.as_bytes()},
        }
        self.copied = []
        self.expunged = False

    def login(self, user, password):
        if password == "bad":
            raise RuntimeError("Authentication failed")
        return "OK", [b"Logged in"]

    def noop(self):
        return "OK", [b"NOOP completed"]

    def logout(self):
        return "BYE", [b"Logged out"]

    def list(self):
        return "OK", list(self.folders)

    def select(self, mailbox, readonly=True):
        self.selected = mailbox.strip('"')
        self.readonly = readonly
        return "OK", [b"2"]

    def response(self, code):
        return code, [self.uid_validity]

    def uid(self, command, *args):
        cmd = command.upper()
        if cmd == "SEARCH":
            criteria = args[1:]
            if "UNSEEN" in criteria:
                uids = [uid for uid, m in self.messages.items() if "\\Seen" not in m["flags"]]
            else:
                uids = list(self.messages.keys())
            return "OK", [" ".join(uids).encode("utf-8")]
        if cmd == "FETCH":
            uid_arg = args[0]
            spec = args[1]
            uids = uid_arg.split(",")
            rows = []
            for uid in uids:
                item = self.messages.get(uid)
                if not item:
                    continue
                flags_str = " ".join(sorted(item["flags"]))
                if "BODY.PEEK[]" in spec:
                    meta = f"{uid} (UID {uid} FLAGS ({flags_str}) BODY[] {{{len(item['raw'])}}}".encode("utf-8")
                    rows.append((meta, item["raw"]))
                elif "HEADER.FIELDS" in spec:
                    header_bytes = item["raw"].split(b"\r\n\r\n", 1)[0].split(b"\n\n", 1)[0] + b"\r\n\r\n"
                    meta = f"{uid} (UID {uid} FLAGS ({flags_str}) BODY[HEADER]".encode("utf-8")
                    rows.append((meta, header_bytes))
                else:
                    rows.append(f"{uid} (UID {uid} FLAGS ({flags_str}))".encode("utf-8"))
            return "OK", rows
        if cmd == "STORE":
            uid, op, flag_expr = args
            item = self.messages[uid]
            flag = flag_expr.strip("()")
            if op.startswith("+"):
                item["flags"].add(flag)
            elif op.startswith("-"):
                item["flags"].discard(flag)
            return "OK", [b"Stored"]
        if cmd == "COPY":
            uid, target = args
            self.copied.append((uid, target.strip('"')))
            return "OK", [b"Copied"]
        raise AssertionError(f"Unexpected IMAP UID command: {command}")

    def expunge(self):
        self.expunged = True
        for uid in [u for u, m in list(self.messages.items()) if "\\Deleted" in m["flags"]]:
            del self.messages[uid]
        return "OK", [b"Expunged"]


class FakeSMTP:
    def __init__(self):
        self.sent_messages = []

    def ehlo(self):
        return 250, b"OK"

    def starttls(self, context=None):
        return 220, b"Ready"

    def login(self, user, password):
        return 235, b"OK"

    def noop(self):
        return 250, b"OK"

    def send_message(self, msg, from_addr=None, to_addrs=None):
        self.sent_messages.append((msg, from_addr, to_addrs))
        return {}

    def quit(self):
        return 221, b"Bye"


class EmailClientPluginTests(unittest.TestCase):
    def test_inbox_listener_and_new_email_events(self):
        options = {"email_address": "user@example.com", "password": "secret"}
        resolved = email_plugin.resolve("email_client", options)
        action = next(a for a in resolved["actions"] if a["name"] == "ensure_inbox_listener")
        self.assertTrue(action["always_sample"])
        self.assertNotIn("sample_interval_ms", next(a for a in resolved["actions"] if a["name"] == "check_inbox"))
        self.assertEqual(email_plugin.resolve("email_client", {**options, "poll_enabled": False}), {})

        fake_imap = FakeIMAP()
        messages = fake_imap.messages.copy()
        fake_imap.messages.clear()
        ctx = RecordingContext()
        client = email_plugin.open_device("email_client", {**options, "poll_enabled": False}, ctx)
        with patch.object(mail.imaplib, "IMAP4_SSL", return_value=fake_imap):
            self.assertFalse(client.run("check_inbox", {})["new_email"])
            fake_imap.messages.update(messages)
            self.assertTrue(client.run("check_inbox", {})["new_email"])
            self.assertEqual([(name, payload["uid"]) for name, payload in ctx.emitted],
                             [("email_received", "101"), ("email_received", "102")])
            self.assertFalse(client.run("check_inbox", {})["new_email"])
            del fake_imap.messages["102"]
            self.assertFalse(client.run("check_inbox", {})["new_email"])
            fake_imap.uid_validity = b"2"
            self.assertFalse(client.run("check_inbox", {})["new_email"])
            fake_imap.messages["102"] = messages["102"]
            self.assertTrue(client.run("check_inbox", {})["new_email"])
            self.assertEqual(len(ctx.emitted), 3)

    def test_idle_notification_checks_for_new_mail_and_closes(self):
        fake_imap = FakeIMAP()
        messages = fake_imap.messages.copy()
        fake_imap.messages.clear()
        ctx = RecordingContext()
        idle = MagicMock()
        idle.__enter__.return_value = idle
        idle.has_capability.return_value = True
        entered_idle = Queue()
        waiting = Queue()
        notifications = Queue()
        idle.idle.side_effect = lambda: entered_idle.put(True)

        def wait_for_notification(timeout):
            waiting.put(True)
            try:
                return [notifications.get(timeout=timeout)]
            except Empty:
                return []

        idle.idle_check.side_effect = wait_for_notification
        options = {"email_address": "user@example.com", "password": "secret"}
        with patch.object(mail, "IMAPClient", return_value=idle), \
             patch.object(mail.imaplib, "IMAP4_SSL", return_value=fake_imap) as connect:
            client = email_plugin.open_device("email_client", options, ctx)
            try:
                entered_idle.get(timeout=3)
                waiting.get(timeout=3)
                client.run("ensure_inbox_listener", {})
                self.assertEqual(connect.call_count, 1)
                self.assertEqual(ctx.emitted, [])
                notifications.put((b"OK", b"Still here"))
                waiting.get(timeout=3)
                self.assertEqual(connect.call_count, 1)
                fake_imap.messages.update(messages)
                notifications.put((2, b"EXISTS"))
                entered_idle.get(timeout=3)
                self.assertEqual(connect.call_count, 2)
                self.assertEqual([payload["uid"] for _, payload in ctx.emitted], ["101", "102"])
                idle.select_folder.assert_called_once_with("INBOX", readonly=True)
            finally:
                client.close()
            self.assertFalse(client._listener.is_alive())
            idle.__exit__.assert_called_once()

    def test_idle_eof_reconnects_and_clears_previous_errors(self):
        options = {"email_address": "user@example.com", "password": "secret"}
        ctx = RecordingContext()
        client = email_plugin.EmailClient(email_plugin.resolve_server_settings(options), ctx, options)
        idle = MagicMock()
        idle.__enter__.return_value = idle
        idle.has_capability.return_value = True

        def disconnected(_):
            client._refresh_inbox()
            raise mail.imaplib.IMAP4.abort("socket error: EOF")

        def recovered(_):
            client._refresh_inbox()
            client._stop.set()

        def failed(_):
            raise OSError("server unavailable")

        attempts = iter([disconnected, failed, recovered])
        with patch.object(mail, "IMAPClient", return_value=idle), \
             patch.object(client, "_check_inbox"), \
             patch.object(client._stop, "wait", return_value=False), \
             patch.object(client, "_watch_idle", side_effect=lambda connection: next(attempts)(connection)):
            # First EOF is transient, a failed reconnect is visible, and success explicitly clears it.
            client._listen_for_mail()

        self.assertEqual(ctx.status, [
            {"available": True, "error": ""},
            {"available": False, "error": "Email listener disconnected: server unavailable"},
            {"available": True, "error": ""},
        ])

    def test_provider_presets_and_custom_validation(self):
        gmail = email_plugin.resolve_server_settings({
            "provider": "gmail",
            "email_address": "me@gmail.com",
            "password": "app-pw",
        })
        self.assertEqual(gmail["imap_host"], "imap.gmail.com")
        self.assertEqual(gmail["smtp_host"], "smtp.gmail.com")
        self.assertEqual(gmail["username"], "me@gmail.com")

        custom = email_plugin.resolve_server_settings({
            "provider": "custom",
            "email_address": "me@example.org",
            "username": "custom-user",
            "imap_host": "mail.example.org",
            "imap_port": 143,
            "imap_security": "starttls",
            "smtp_host": "smtp.example.org",
            "smtp_port": 587,
            "smtp_security": "starttls",
        })
        self.assertEqual(custom["imap_host"], "mail.example.org")
        self.assertEqual(custom["imap_port"], 143)
        self.assertEqual(custom["username"], "custom-user")

        with self.assertRaises(ValueError):
            email_plugin.resolve_server_settings({"provider": "custom", "email_address": "bad-email"})
        with self.assertRaises(ValueError):
            email_plugin.resolve_server_settings({"provider": "custom", "email_address": "a@b.com", "imap_host": ""})

    def test_imap_and_smtp_actions(self):
        fake_imap = FakeIMAP()
        fake_smtp = FakeSMTP()
        ctx = RecordingContext()
        client = email_plugin.open_device("email_client", {
            "provider": "outlook",
            "email_address": "user@example.com",
            "display_name": "PinPilot",
            "password": "secret",
            "poll_enabled": False,
        }, ctx)

        with patch.object(mail.imaplib, "IMAP4_SSL", return_value=fake_imap), \
             patch.object(mail.smtplib, "SMTP", return_value=fake_smtp):
            conn = client.run("test_connection", {})
            self.assertTrue(conn["imap_ok"])
            self.assertTrue(conn["smtp_ok"])

            folders = client.run("list_folders", {})["folders"]
            self.assertEqual([f["name"] for f in folders], ["INBOX", "Sent", "Trash"])

            listed = client.run("list_messages", {"folder": "INBOX", "limit": 10, "page": 1})
            self.assertEqual(listed["total"], 2)
            self.assertEqual(listed["unread_count"], 1)
            self.assertEqual([m["uid"] for m in listed["messages"]], ["102", "101"])
            self.assertEqual(ctx.published[-1]["unread_count"], 1)

            read = client.run("read_message", {"folder": "INBOX", "uid": "102", "mark_read": True})
            self.assertEqual(read["subject"], "Sensor Alert")
            self.assertIn("<p>Alert <b>HTML</b></p>", read["message"]["html_body"])
            self.assertTrue(read["message"]["seen"])

            flags = client.run("update_flags", {"folder": "INBOX", "uid": "101", "flagged": True})
            self.assertTrue(flags["flagged"])

            sent = client.run("send_email", {
                "to": "dest@example.com",
                "subject": "Test",
                "body": "Hello from PinPilot",
            })
            self.assertTrue(sent["sent"])
            self.assertEqual(len(fake_smtp.sent_messages), 1)
            self.assertEqual(ctx.emitted[-1][0], "email_sent")

            # Check inbox detects new arrival when a higher UID appears.
            first_check = client.run("check_inbox", {})
            self.assertFalse(first_check["new_email"])
            msg3 = EmailMessage()
            msg3["From"] = "Carol <carol@example.com>"
            msg3["Subject"] = "New Arrival"
            msg3["Date"] = "Wed, 16 Dec 2026 12:00:00 +0000"
            msg3.set_content("Hi")
            fake_imap.messages["103"] = {"flags": set(), "raw": msg3.as_bytes()}
            second_check = client.run("check_inbox", {})
            self.assertTrue(second_check["new_email"])
            self.assertEqual(ctx.emitted[-1][0], "email_received")
            self.assertEqual(ctx.emitted[-1][1]["uid"], "103")

            deleted = client.run("delete_message", {"folder": "INBOX", "uid": "101", "permanent": False})
            self.assertTrue(deleted["deleted"])
            self.assertEqual(fake_imap.copied, [("101", "Trash")])
            self.assertNotIn("101", fake_imap.messages)

    def test_notes_calendar_and_contacts_actions(self):
        fake_imap = FakeIMAP()
        note_msg = EmailMessage()
        note_msg["Subject"] = "Lab Checklist"
        note_msg["Date"] = "Wed, 16 Dec 2026 09:00:00 +0000"
        note_msg.set_content("Check sensors")
        fake_imap.messages["201"] = {"flags": {"\\Seen"}, "raw": note_msg.as_bytes()}
        fake_imap.append = lambda mailbox, flags, date_time, raw: ("OK", [b"[APPENDUID 1 202]"])
        fake_imap.create = lambda mailbox: ("OK", [b"Created"])

        ctx = RecordingContext()
        client = email_plugin.open_device("email_client", {
            "provider": "icloud",
            "email_address": "user@icloud.com",
            "password": "app-password",
            "poll_enabled": False,
        }, ctx)

        with patch.object(mail.imaplib, "IMAP4_SSL", return_value=fake_imap):
            notes = client.run("list_notes", {})["notes"]
            self.assertEqual(len(notes), 3)
            saved = client.run("save_note", {"title": "New Note", "body": "Note content"})
            self.assertTrue(saved["saved"])
            deleted_note = client.run("delete_note", {"uid": "201"})
            self.assertTrue(deleted_note["deleted"])

        class FakeResp:
            def __init__(self, status_code, text, url="https://dav.example.com/"):
                self.status_code = status_code
                self.text = text
                self.url = url

        def fake_dav_request(method, url, *, body=None, depth=None, content_type=""):
            if method == "PROPFIND" and depth == 0:
                return FakeResp(207, (
                    '<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav" xmlns:k="urn:ietf:params:xml:ns:carddav">'
                    '<d:response><d:propstat><d:prop>'
                    '<c:calendar-home-set><d:href>https://dav.example.com/cal/</d:href></c:calendar-home-set>'
                    '<k:addressbook-home-set><d:href>https://dav.example.com/book/</d:href></k:addressbook-home-set>'
                    '</d:prop></d:propstat></d:response></d:multistatus>'
                ), url)
            if method == "PROPFIND" and depth == 1:
                tag = "calendar" if "/cal/" in url else "addressbook"
                ns = "urn:ietf:params:xml:ns:caldav" if tag == "calendar" else "urn:ietf:params:xml:ns:carddav"
                return FakeResp(207, (
                    f'<d:multistatus xmlns:d="DAV:" xmlns:c="{ns}">'
                    f'<d:response><d:href>{url}default/</d:href><d:propstat><d:prop>'
                    f'<d:resourcetype><d:collection/><c:{tag}/></d:resourcetype>'
                    '</d:prop></d:propstat></d:response></d:multistatus>'
                ), url)
            if method == "REPORT" and "calendar-query" in (body or ""):
                return FakeResp(207, (
                    '<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                    '<d:response><d:href>https://dav.example.com/cal/default/ev1.ics</d:href>'
                    '<d:propstat><d:prop><c:calendar-data>'
                    f'BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:ev1\r\nSUMMARY:Team Sync\r\nDTSTART:{datetime.now().strftime("%Y%m%d")}T100000Z\r\nEND:VEVENT\r\nEND:VCALENDAR'
                    '</c:calendar-data></d:prop></d:propstat></d:response></d:multistatus>'
                ), url)
            if method == "REPORT" and "addressbook-query" in (body or ""):
                return FakeResp(207, (
                    '<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:carddav">'
                    '<d:response><d:href>https://dav.example.com/book/default/c1.vcf</d:href>'
                    '<d:propstat><d:prop><c:address-data>'
                    'BEGIN:VCARD\r\nVERSION:3.0\r\nUID:c1\r\nFN:Ada Lovelace\r\nEMAIL:ada@example.com\r\nEND:VCARD'
                    '</c:address-data></d:prop></d:propstat></d:response></d:multistatus>'
                ), url)
            return FakeResp(201, "", url)

        with patch.object(client, "_dav_request", side_effect=fake_dav_request):
            ev_list = client.run("list_events", {})
            self.assertEqual(ev_list["events"][0]["summary"], "Team Sync")
            self.assertEqual(ev_list["today_events_count"], 1)
            self.assertEqual(ctx.published[-1]["today_events_count"], 1)
            created_ev = client.run("create_event", {"summary": "Deploy", "start": "2026-12-17T09:00"})
            self.assertTrue(created_ev["created"])
            self.assertTrue(client.run("delete_event", {"href": ev_list["events"][0]["href"]})["deleted"])

            contacts = client.run("list_contacts", {})["contacts"]
            self.assertEqual(contacts[0]["name"], "Ada Lovelace")
            saved_c = client.run("save_contact", {"name": "Grace Hopper", "email": "grace@example.com"})
            self.assertTrue(saved_c["saved"])
            self.assertTrue(client.run("delete_contact", {"href": contacts[0]["href"]})["deleted"])


class EmailClientApiTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {
            "PINPILOT_GPIO_MODE": "mock",
            "PINPILOT_DB_PATH": str(root / "pinpilot.db"),
            "PINPILOT_SECRET_FILE": str(root / "secret.key"),
            "PINPILOT_SECRET_KEY": "test-only",
            "PINPILOT_PLUGIN_DIR": str(root / "plugins"),
        }))
        original = v2.KINDS["email_client"]
        package_root = root / "email_client"
        compile_panel(original.root, package_root)
        package = v2.Package(package_root)
        self.addCleanup(v2.register, original)
        v2.register(package)
        self.enterContext(patch.object(main, "manager", HardwareManager("mock")))
        self.enterContext(patch.dict(application.api.dependency_overrides, {require_user: lambda: "test"}))
        self.client = self.enterContext(TestClient(application.api))

    def test_email_client_device_and_panel_assets(self):
        created = self.client.post("/api/devices", json={
            "name": "Home Mail",
            "kind": "email_client",
            "options": {
                "provider": "gmail",
                "email_address": "home@example.com",
                "password": "app-password",
                "poll_enabled": False,
            },
        })
        self.assertEqual(created.status_code, 201, created.text)
        device = created.json()
        panel_url = main.manager.definition(device["id"]).panels["source"]
        response = self.client.get(panel_url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("sandbox allow-scripts", response.headers["Content-Security-Policy"])
        self.assertIn('src="index.panel.js"', response.text)
        self.assertNotIn("<form", response.text)
        self.assertNotIn("autofocus", response.text)
        for asset in ("index.panel.js", "index.panel.css"):
            bundle = self.client.get(panel_url.rsplit("/", 1)[0] + "/" + asset)
            self.assertEqual(bundle.status_code, 200)
            self.assertTrue(bundle.content)


if __name__ == "__main__":
    unittest.main()
