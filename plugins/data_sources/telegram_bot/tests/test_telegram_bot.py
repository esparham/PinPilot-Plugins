"""Tests for the marketplace Telegram Bot data source plugin."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from tests.support import driver

TelegramBot = driver("telegram_bot").TelegramBot


class RecordingContext:
    def __init__(self):
        self.published = []
        self.emitted = []

    def publish(self, values):
        self.published.append(dict(values))

    def emit(self, name, payload):
        self.emitted.append((name, dict(payload)))


class TelegramBotTests(unittest.TestCase):
    def test_send_message_uses_default_chat_id(self):
        ctx = RecordingContext()
        bot = TelegramBot(ctx, {"bot_token": "123:abc", "default_chat_id": "999"})
        with patch.object(bot, "_api_call", return_value={"message_id": 42, "chat": {"id": 999}}) as api_call:
            res = bot.run("send_message", {"text": "Hello Pi"})
        self.assertEqual(res, {"sent": True, "message_id": 42, "chat_id": "999"})
        api_call.assert_called_once_with(
            "sendMessage",
            {"chat_id": "999", "text": "Hello Pi", "disable_notification": False},
        )

    def test_poll_updates_emits_message_and_command(self):
        ctx = RecordingContext()
        bot = TelegramBot(ctx, {"bot_token": "123:abc", "allowed_chat_ids": "100"})
        updates = [
            {
                "update_id": 10,
                "message": {
                    "message_id": 1,
                    "date": 1700000000,
                    "chat": {"id": 100},
                    "from": {"id": 100, "first_name": "Alice", "username": "alice"},
                    "text": "/status gpio",
                },
            },
            {
                "update_id": 11,
                "message": {
                    "message_id": 2,
                    "date": 1700000001,
                    "chat": {"id": 200},
                    "from": {"id": 200, "first_name": "Bob"},
                    "text": "ignored",
                },
            },
        ]
        with patch.object(bot, "_api_call", return_value=updates):
            res = bot.run("poll_updates", {"limit": 10})

        self.assertEqual(res["count"], 1)
        self.assertEqual(len(ctx.emitted), 2)
        self.assertEqual(ctx.emitted[0][0], "message_received")
        self.assertEqual(ctx.emitted[1][0], "command_received")
        self.assertEqual(ctx.emitted[1][1]["command"], "status")
        self.assertEqual(ctx.emitted[1][1]["args"], "gpio")
        self.assertEqual(len(ctx.published), 1)
        self.assertEqual(ctx.published[0]["last_chat_id"], "100")


    def test_inline_keyboard_and_filtered_button_event(self):
        ctx = RecordingContext()
        bot = TelegramBot(ctx, {"bot_token": "123:abc", "default_chat_id": "100", "allowed_chat_ids": "100"})
        keyboard = [[{"text": "Toggle", "callback_data": "toggle"}]]
        with patch.object(bot, "_api_call", return_value={"message_id": 42, "chat": {"id": 100}}) as api:
            bot.run("send_message", {"text": "Choose", "inline_keyboard": keyboard})
        self.assertEqual(api.call_args.args[1]["reply_markup"], {"inline_keyboard": keyboard})

        updates = [
            {"update_id": index, "callback_query": {"id": str(index), "from": {"first_name": "Alice"},
             "data": "toggle", "message": {"chat": {"id": chat}, "message_id": 42}}}
            for index, chat in ((1, 200), (2, 100))
        ]
        with patch.object(bot, "_api_call", return_value=updates):
            bot.run("poll_updates")
        self.assertEqual(len(ctx.emitted), 1)
        self.assertEqual(ctx.emitted[0][0], "button_pressed")
        self.assertEqual(ctx.emitted[0][1]["callback_query_id"], "2")


if __name__ == "__main__":
    unittest.main()
