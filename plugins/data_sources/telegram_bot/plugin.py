"""Telegram Bot data source plugin using the Telegram Bot API."""

from __future__ import annotations

import json
from pathlib import Path
from threading import Lock
import httpx


TELEGRAM_API_BASE = "https://api.telegram.org"


def _parse_allowed_chat_ids(raw: str | None) -> set[str]:
    if not raw:
        return set()
    return {item.strip() for item in str(raw).split(",") if item.strip()}


def _format_sender(user: dict) -> str:
    first = str(user.get("first_name") or "").strip()
    last = str(user.get("last_name") or "").strip()
    full = f"{first} {last}".strip()
    if full:
        return full
    username = str(user.get("username") or "").strip()
    if username:
        return f"@{username}"
    return str(user.get("id") or "Unknown")


class TelegramBot:
    """PinPilot v2 data source for sending and polling Telegram bot messages."""

    def __init__(self, context, options=None, **_kwargs):
        self.context = context
        self.options = dict(options or {})
        self._lock = Lock()
        self._last_update_id: int | None = None
        self._recent_messages: list[dict] = []

    def _token(self) -> str:
        token = str(self.options.get("bot_token") or "").strip()
        if not token:
            raise ValueError("Telegram bot_token is required.")
        return token

    def _resolve_chat_id(self, parameters: dict) -> str:
        chat_id = str(parameters.get("chat_id") or self.options.get("default_chat_id") or "").strip()
        if not chat_id:
            raise ValueError("chat_id is required (or set default_chat_id in plugin options).")
        return chat_id

    def _api_call(self, method: str, payload: dict | None = None, timeout: float = 15.0):
        url = f"{TELEGRAM_API_BASE}/bot{self._token()}/{method}"
        with httpx.Client(timeout=timeout) as client:
            try:
                response = client.post(url, json=payload or {})
            except httpx.HTTPError:
                raise RuntimeError(f"Telegram API request failed on {method}") from None
            try:
                data = response.json()
            except ValueError:
                raise RuntimeError(f"Telegram API returned non-JSON response ({response.status_code})")
        if not response.is_success or not data.get("ok"):
            raise RuntimeError(data.get("description") or f"Telegram API error on {method} ({response.status_code})")
        return data.get("result")

    def _get_me(self) -> dict:
        result = self._api_call("getMe")
        return {
            "ok": True,
            "bot_id": int(result.get("id") or 0),
            "username": str(result.get("username") or ""),
            "first_name": str(result.get("first_name") or ""),
        }

    def _send_message(self, parameters: dict) -> dict:
        chat_id = self._resolve_chat_id(parameters)
        text = str(parameters.get("text") or "")
        if not text:
            raise ValueError("text is required.")

        payload: dict = {
            "chat_id": chat_id,
            "text": text,
            "disable_notification": bool(parameters.get("disable_notification", False)),
        }
        parse_mode = str(parameters.get("parse_mode") or "").strip()
        if parse_mode:
            payload["parse_mode"] = parse_mode
        reply_to = int(parameters.get("reply_to_message_id") or 0)
        if reply_to > 0:
            payload["reply_parameters"] = {"message_id": reply_to}

        if parameters.get("inline_keyboard"):
            keyboard = parameters["inline_keyboard"]
            if not isinstance(keyboard, list) or not all(isinstance(row, list) for row in keyboard):
                raise ValueError("Inline keyboard must be an array of button rows")
            payload["reply_markup"] = {"inline_keyboard": keyboard}
        result = self._api_call("sendMessage", payload)
        return {
            "sent": True,
            "message_id": int(result.get("message_id") or 0),
            "chat_id": str((result.get("chat") or {}).get("id") or chat_id),
        }

    def _send_location(self, parameters):
        chat_id = self._resolve_chat_id(parameters)
        result = self._api_call("sendLocation", {"chat_id": chat_id, "latitude": parameters["latitude"],
                                                 "longitude": parameters["longitude"]})
        return {"sent": True, "message_id": int(result["message_id"]), "chat_id": str(result["chat"]["id"])}

    def _send_chat_action(self, parameters):
        result = self._api_call("sendChatAction", {"chat_id": self._resolve_chat_id(parameters),
                                                   "action": parameters["action"]})
        return {"ok": bool(result)}

    def _answer_callback(self, parameters):
        result = self._api_call("answerCallbackQuery", {
            "callback_query_id": parameters["callback_query_id"],
            "text": parameters.get("text", ""),
            "show_alert": parameters.get("show_alert", False),
        })
        return {"ok": bool(result)}

    def _send_photo(self, parameters: dict) -> dict:
        chat_id = self._resolve_chat_id(parameters)
        photo = str(parameters.get("photo") or "").strip()
        if not photo:
            raise ValueError("photo URL or file_id is required.")
        payload: dict = {
            "chat_id": chat_id,
            "photo": photo,
            "disable_notification": bool(parameters.get("disable_notification", False)),
        }
        caption = str(parameters.get("caption") or "")
        if caption:
            payload["caption"] = caption
        parse_mode = str(parameters.get("parse_mode") or "").strip()
        if parse_mode:
            payload["parse_mode"] = parse_mode

        result = self._api_call("sendPhoto", payload)
        return {
            "sent": True,
            "message_id": int(result.get("message_id") or 0),
            "chat_id": str((result.get("chat") or {}).get("id") or chat_id),
        }

    def _send_document(self, parameters: dict) -> dict:
        chat_id = self._resolve_chat_id(parameters)
        document = str(parameters.get("document") or "").strip()
        if not document:
            raise ValueError("document URL or file_id is required.")
        payload: dict = {
            "chat_id": chat_id,
            "document": document,
            "disable_notification": bool(parameters.get("disable_notification", False)),
        }
        caption = str(parameters.get("caption") or "")
        if caption:
            payload["caption"] = caption

        result = self._api_call("sendDocument", payload)
        return {
            "sent": True,
            "message_id": int(result.get("message_id") or 0),
            "chat_id": str((result.get("chat") or {}).get("id") or chat_id),
        }

    def _edit_message(self, parameters: dict) -> dict:
        chat_id = self._resolve_chat_id(parameters)
        message_id = int(parameters.get("message_id") or 0)
        text = str(parameters.get("text") or "")
        if message_id <= 0 or not text:
            raise ValueError("message_id and text are required.")
        payload: dict = {"chat_id": chat_id, "message_id": message_id, "text": text}
        parse_mode = str(parameters.get("parse_mode") or "").strip()
        if parse_mode:
            payload["parse_mode"] = parse_mode
        result = self._api_call("editMessageText", payload)
        return {
            "edited": True,
            "message_id": int(result.get("message_id") or message_id) if isinstance(result, dict) else message_id,
        }

    def _delete_message(self, parameters: dict) -> dict:
        chat_id = self._resolve_chat_id(parameters)
        message_id = int(parameters.get("message_id") or 0)
        if message_id <= 0:
            raise ValueError("message_id is required.")
        self._api_call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})
        return {"deleted": True}

    def _get_chat(self, parameters: dict) -> dict:
        chat_id = self._resolve_chat_id(parameters)
        result = self._api_call("getChat", {"chat_id": chat_id})
        return {
            "chat_id": str(result.get("id") or chat_id),
            "type": str(result.get("type") or ""),
            "title": str(result.get("title") or result.get("first_name") or ""),
            "username": str(result.get("username") or ""),
        }

    def _get_my_commands(self) -> dict:
        result = self._api_call("getMyCommands") or []
        return {"commands": result}

    def _set_my_commands(self, parameters: dict) -> dict:
        raw = parameters.get("commands")
        if isinstance(raw, str):
            commands = json.loads(raw)
        elif isinstance(raw, list):
            commands = raw
        else:
            raise ValueError("commands must be a JSON array of {command, description} objects.")
        self._api_call("setMyCommands", {"commands": commands})
        return {"ok": True}

    def _get_webhook_info(self) -> dict:
        result = self._api_call("getWebhookInfo") or {}
        return {
            "url": str(result.get("url") or ""),
            "pending_update_count": int(result.get("pending_update_count") or 0),
            "last_error_message": str(result.get("last_error_message") or ""),
        }

    def _set_webhook(self, parameters: dict) -> dict:
        url = str(parameters.get("url") or "").strip()
        if not url.startswith("https://"):
            raise ValueError("Telegram webhooks require an https:// URL.")
        payload: dict = {"url": url}
        secret_token = str(parameters.get("secret_token") or "").strip()
        if secret_token:
            payload["secret_token"] = secret_token
        self._api_call("setWebhook", payload)
        return {"ok": True}

    def _delete_webhook(self, parameters: dict) -> dict:
        drop = bool(parameters.get("drop_pending_updates", False))
        self._api_call("deleteWebhook", {"drop_pending_updates": drop})
        return {"ok": True}

    def _poll_updates(self, parameters: dict) -> dict:
        limit = max(1, min(100, int(parameters.get("limit") or 20)))
        allowed = _parse_allowed_chat_ids(self.options.get("allowed_chat_ids"))

        with self._lock:
            payload: dict = {"limit": limit, "timeout": 0, "allowed_updates": ["message", "edited_message", "callback_query"]}
            if self._last_update_id is not None:
                payload["offset"] = self._last_update_id + 1

            updates = self._api_call("getUpdates", payload) or []
            new_messages: list[dict] = []

            for update in updates:
                update_id = int(update.get("update_id") or 0)
                if self._last_update_id is None or update_id > self._last_update_id:
                    self._last_update_id = update_id

                callback = update.get("callback_query")
                if isinstance(callback, dict):
                    sender = callback.get("from") or {}
                    message = callback.get("message") or {}
                    chat_id = str((message.get("chat") or {}).get("id") or "")
                    if not allowed or chat_id in allowed:
                        self.context.emit("button_pressed", {
                            "callback_query_id": str(callback["id"]),
                            "data": str(callback.get("data") or ""),
                            "chat_id": chat_id,
                            "message_id": int(message.get("message_id") or 0),
                            "from_user": _format_sender(sender),
                        })
                    continue

                msg = update.get("message") or update.get("edited_message")
                if not isinstance(msg, dict):
                    continue

                chat = msg.get("chat") or {}
                chat_id = str(chat.get("id") or "")
                if allowed and chat_id not in allowed:
                    continue

                sender = msg.get("from") or {}
                text = str(msg.get("text") or msg.get("caption") or "")
                item = {
                    "update_id": update_id,
                    "message_id": int(msg.get("message_id") or 0),
                    "chat_id": chat_id,
                    "from_user": _format_sender(sender),
                    "username": str(sender.get("username") or ""),
                    "text": text,
                    "date": int(msg.get("date") or 0),
                }
                new_messages.append(item)
                self._recent_messages.append(item)
                self._recent_messages = self._recent_messages[-50:]

                self.context.emit("message_received", item)
                if text.startswith("/"):
                    parts = text.split(None, 1)
                    cmd = parts[0].split("@", 1)[0].lstrip("/")
                    args = parts[1] if len(parts) > 1 else ""
                    self.context.emit(
                        "command_received",
                        {
                            "command": cmd,
                            "args": args,
                            "message_id": item["message_id"],
                            "chat_id": chat_id,
                            "from_user": item["from_user"],
                            "username": item["username"],
                            "text": text,
                        },
                    )

            if self._recent_messages:
                latest = self._recent_messages[-1]
                self.context.publish(
                    {
                        "last_message": latest["text"],
                        "last_chat_id": latest["chat_id"],
                        "last_from": latest["from_user"],
                        "new_count": len(new_messages),
                    }
                )

            else:
                self.context.publish({"new_count": 0})

            return {
                "messages": list(self._recent_messages),
                "count": len(new_messages),
            }

    def run(self, name: str, parameters: dict | None = None) -> dict:
        params = dict(parameters or {})
        handlers = {
            "send_message": lambda: self._send_message(params),
            "send_location": lambda: self._send_location(params),
            "send_chat_action": lambda: self._send_chat_action(params),
            "answer_callback": lambda: self._answer_callback(params),
            "send_photo": lambda: self._send_photo(params),
            "send_document": lambda: self._send_document(params),
            "edit_message": lambda: self._edit_message(params),
            "delete_message": lambda: self._delete_message(params),
            "poll_updates": lambda: self._poll_updates(params),
            "get_chat": lambda: self._get_chat(params),
            "get_my_commands": self._get_my_commands,
            "set_my_commands": lambda: self._set_my_commands(params),
            "get_webhook_info": self._get_webhook_info,
            "set_webhook": lambda: self._set_webhook(params),
            "delete_webhook": lambda: self._delete_webhook(params),
            "get_me": self._get_me,
            "test_connection": lambda: {
                "ok": (info := self._get_me())["ok"],
                "username": info["username"],
                "first_name": info["first_name"],
            },
        }
        handler = handlers.get(name)
        if handler is None:
            raise ValueError(f"Unknown action: {name}")
        return handler()


def resolve(kind, options):
    if not options.get("poll_enabled", True):
        return {}
    spec = json.loads(Path(__file__).with_name("plugin.json").read_text())["devices"][0]
    actions = spec["actions"]
    return {"actions": [
        {**action, "sample_interval_ms": options["poll_interval_seconds"] * 1000, "always_sample": True}
        if action["name"] == "poll_updates" else action for action in actions
    ]}


def open_device(kind, options, context):
    if kind != "telegram_bot":
        raise ValueError(f"Unsupported device kind: {kind}")
    return TelegramBot(context, options)


Plugin = TelegramBot
