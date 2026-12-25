"""Email client plugin entry points and serialized action dispatch."""

from __future__ import annotations
import json
from pathlib import Path
from threading import Event, Lock, Thread
from backend.plugins.sdk import draft_action
from settings import resolve_server_settings
from mail import MailActions
from dav import DavActions


def resolve(kind, options):
    resolve_server_settings(options)
    if not options.get("poll_enabled", True):
        return {}
    actions = json.loads(Path(__file__).with_name("plugin.json").read_text())["devices"][0]["actions"]
    return {"actions": [
        {**action, "sample_interval_ms": 30000, "always_sample": True}
        if action["name"] == "ensure_inbox_listener" else action for action in actions
    ]}


def open_device(kind, options, context):
    client = EmailClient(resolve_server_settings(options), context, options)
    client.ensure_inbox_listener()
    return client


class EmailClient(MailActions, DavActions):
    def __init__(self, settings, context, options):
        self.settings = settings
        self.context = context
        self._lock = Lock()
        self._last_seen_uid = None
        self._uid_validity = None
        self._stop = Event()
        self._listener = None
        self._listener_ready = False
        self._listen_enabled = options.get("poll_enabled", True) and not draft_action.get()
        self._fallback_interval = options.get("poll_interval_seconds", 30)

    def ensure_inbox_listener(self):
        if self._listen_enabled and not self._stop.is_set() and (self._listener is None or not self._listener.is_alive()):
            self._listener = Thread(target=self._listen_for_mail, daemon=True, name="email-inbox")
            self._listener.start()

    def close(self):
        self._stop.set()
        if self._listener is not None:
            self._listener.join(timeout=2)

    def run(self, name, parameters):
        if name == "ensure_inbox_listener":
            self.ensure_inbox_listener()
            return {}
        with self._lock:
            if name == "test_connection":
                return self._test_connection()
            if name == "check_inbox":
                return self._check_inbox()
            if name == "list_folders":
                return self._list_folders()
            if name == "list_messages":
                return self._list_messages(parameters)
            if name == "read_message":
                return self._read_message(parameters)
            if name == "send_email":
                return self._send_email(parameters)
            if name == "update_flags":
                return self._update_flags(parameters)
            if name == "delete_message":
                return self._delete_message(parameters)
            if name == "list_notes":
                return self._list_notes()
            if name == "save_note":
                return self._save_note(parameters)
            if name == "delete_note":
                return self._delete_note(parameters)
            if name == "list_events":
                return self._list_events()
            if name == "create_event":
                return self._create_event(parameters)
            if name == "delete_event":
                return self._delete_event(parameters)
            if name == "list_contacts":
                return self._list_contacts()
            if name == "save_contact":
                return self._save_contact(parameters)
            if name == "delete_contact":
                return self._delete_contact(parameters)
        raise ValueError(f"Unsupported action: {name}")
