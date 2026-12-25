"""Email client MAIL operations."""

from __future__ import annotations
from contextlib import contextmanager
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import formataddr, formatdate, make_msgid
import imaplib
import smtplib
import ssl
from time import monotonic
from imapclient import IMAPClient
from parsing import (
    MAX_BODY_CHARS, FOLDER_PRIORITY, _decode_header_value, _format_iso_date, _quote_mailbox,
    _parse_folder_line, _extract_flags, _extract_uid, _decode_payload, _parse_addresses,
)


class MailActions:
    def _listen_for_mail(self):
        while not self._stop.is_set():
            try:
                self._require_password()
                settings = self.settings
                security = settings["imap_security"]
                with IMAPClient(settings["imap_host"], port=settings["imap_port"],
                                ssl=security == "ssl", timeout=12) as client:
                    if self._stop.is_set():
                        return
                    if security == "starttls":
                        client.starttls(ssl_context=ssl.create_default_context())
                    client.login(settings["username"], settings["password"])
                    if self._stop.is_set():
                        return
                    if client.has_capability("IDLE"):
                        client.select_folder(settings["default_folder"], readonly=True)
                        self._watch_idle(client)
                        continue
                # Compatibility fallback for servers that lack the IDLE extension.
                while not self._stop.is_set():
                    self._refresh_inbox()
                    self._stop.wait(self._fallback_interval)
            except Exception as exc:
                if not self._stop.is_set():
                    # Mail servers may close a healthy IDLE session. Give it an immediate retry
                    # before reporting the source as unavailable.
                    reconnecting = self._listener_ready and isinstance(exc, (OSError, imaplib.IMAP4.abort))
                    self._listener_ready = False
                    if not reconnecting:
                        self.context.publish_status({"available": False, "error": f"Email listener disconnected: {exc}"[:512]})
                    self._stop.wait(1 if reconnecting else 5)

    def _watch_idle(self, client):
        while not self._stop.is_set():
            self._refresh_inbox()
            if self._stop.is_set():
                break
            client.idle()
            try:
                # Refresh the IDLE command before the server's inactivity timeout.
                deadline = monotonic() + 25 * 60
                while not self._stop.is_set() and monotonic() < deadline:
                    started = monotonic()
                    responses = client.idle_check(timeout=1)
                    if any(response[0] == b"BYE" or (len(response) > 1 and response[1] in
                           (b"EXISTS", b"RECENT", b"EXPUNGE", b"FETCH")) for response in responses):
                        break
                    # A closed socket can wake idle_check immediately with no response.
                    if not responses and monotonic() - started < 0.1:
                        break
            finally:
                client.idle_done()

    def _refresh_inbox(self):
        with self._lock:
            if not self._stop.is_set():
                self._check_inbox()
                if not self._stop.is_set():
                    self._listener_ready = True
                    self.context.publish_status({"available": True, "error": ""})

    def _require_password(self):
        if not self.settings["password"]:
            raise ValueError("Password or app password is required to connect.")

    @contextmanager
    def _imap(self):
        self._require_password()
        host = self.settings["imap_host"]
        port = self.settings["imap_port"]
        security = self.settings["imap_security"]
        client = None
        try:
            if security == "ssl":
                client = imaplib.IMAP4_SSL(host, port, timeout=12, ssl_context=ssl.create_default_context())
            elif security == "starttls":
                client = imaplib.IMAP4(host, port, timeout=12)
                client.starttls(ssl_context=ssl.create_default_context())
            else:
                client = imaplib.IMAP4(host, port, timeout=12)
            status, _ = client.login(self.settings["username"], self.settings["password"])
            if status != "OK":
                raise RuntimeError("IMAP login failed.")
            yield client
        finally:
            if client is not None:
                try:
                    client.logout()
                except Exception:
                    pass

    @contextmanager
    def _smtp(self):
        self._require_password()
        host = self.settings["smtp_host"]
        port = self.settings["smtp_port"]
        security = self.settings["smtp_security"]
        client = None
        try:
            if security == "ssl":
                client = smtplib.SMTP_SSL(host, port, timeout=15, context=ssl.create_default_context())
            elif security == "starttls":
                client = smtplib.SMTP(host, port, timeout=15)
                client.ehlo()
                client.starttls(context=ssl.create_default_context())
                client.ehlo()
            else:
                client = smtplib.SMTP(host, port, timeout=15)
            client.login(self.settings["username"], self.settings["password"])
            yield client
        finally:
            if client is not None:
                try:
                    client.quit()
                except Exception:
                    pass

    def _select(self, client, folder, *, readonly=True):
        target = folder or self.settings["default_folder"]
        status, data = client.select(_quote_mailbox(target), readonly=readonly)
        if status != "OK":
            detail = data[0].decode("utf-8", errors="replace") if data and isinstance(data[0], bytes) else ""
            raise ValueError(f"Could not open folder '{target}': {detail or status}")
        return target

    def _uid_search(self, client, *criteria):
        status, data = client.uid("SEARCH", None, *criteria)
        if status != "OK":
            raise RuntimeError("Could not search mail folder.")
        raw = data[0].decode("utf-8", errors="replace") if data and data[0] else ""
        return [token for token in raw.split() if token.isdigit()]

    def _fetch_headers(self, client, uids):
        if not uids:
            return []
        uid_set = ",".join(uids)
        status, data = client.uid(
            "FETCH",
            uid_set,
            "(FLAGS BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE MESSAGE-ID CONTENT-TYPE)])",
        )
        if status != "OK" or not data:
            return []
        items = []
        for entry in data:
            if not isinstance(entry, tuple) or len(entry) < 2:
                continue
            meta, raw_headers = entry[0], entry[1]
            uid = _extract_uid(meta)
            if not uid:
                continue
            flags = _extract_flags(meta)
            msg = BytesParser(policy=policy.default).parsebytes(raw_headers)
            content_type = (msg.get("Content-Type") or "").lower()
            items.append({
                "uid": uid,
                "from": _decode_header_value(msg.get("From")),
                "to": _decode_header_value(msg.get("To")),
                "subject": _decode_header_value(msg.get("Subject")) or "(No subject)",
                "date": _format_iso_date(msg.get("Date")),
                "message_id": (msg.get("Message-ID") or "").strip(),
                "seen": "\\Seen" in flags,
                "flagged": "\\Flagged" in flags,
                "has_attachments": "multipart/mixed" in content_type,
            })
        order = {uid: index for index, uid in enumerate(uids)}
        items.sort(key=lambda item: order.get(item["uid"], 0))
        return items

    def _publish_inbox_summary(self, folder, unread_count, latest):
        self.context.publish({
            "unread_count": unread_count,
            "latest_from": latest["from"] if latest else "",
            "latest_subject": latest["subject"] if latest else "",
            "latest_date": latest["date"] if latest else "",
            "folder": folder,
        })

    def _list_folders(self):
        with self._imap() as client:
            status, data = client.list()
            if status != "OK":
                raise RuntimeError("Could not list mail folders.")
        folders = []
        for line in data or []:
            parsed = _parse_folder_line(line)
            if parsed and "\\Noselect" not in parsed["flags"]:
                folders.append(parsed)
        folders.sort(key=lambda item: (FOLDER_PRIORITY.get(item["name"].lower().split("/")[-1], 99), item["name"].lower()))
        return {"folders": folders}

    def _list_messages(self, parameters):
        folder = (parameters.get("folder") or self.settings["default_folder"]).strip() or "INBOX"
        search = (parameters.get("search") or "").strip()
        unread_only = bool(parameters.get("unread_only", False))
        limit = max(1, min(100, int(parameters.get("limit") or 25)))
        page = max(1, int(parameters.get("page") or 1))

        with self._imap() as client:
            selected = self._select(client, folder, readonly=True)
            unseen_uids = self._uid_search(client, "UNSEEN")
            unread_count = len(unseen_uids)

            criteria = []
            if unread_only:
                criteria.append("UNSEEN")
            if search:
                safe_term = search.replace('"', "")
                criteria.extend(["TEXT", f'"{safe_term}"'])
            if not criteria:
                criteria.append("ALL")

            all_uids = self._uid_search(client, *criteria)
            all_uids.reverse()
            total = len(all_uids)
            start = (page - 1) * limit
            page_uids = all_uids[start:start + limit]
            messages = self._fetch_headers(client, page_uids)

        if selected.upper() == "INBOX" and not search and not unread_only and page == 1:
            self._publish_inbox_summary(selected, unread_count, messages[0] if messages else None)

        return {
            "messages": messages,
            "total": total,
            "unread_count": unread_count,
            "folder": selected,
            "page": page,
            "has_more": start + limit < total,
        }

    def _read_message(self, parameters):
        folder = (parameters.get("folder") or self.settings["default_folder"]).strip() or "INBOX"
        uid = str(parameters.get("uid") or "").strip()
        if not uid.isdigit():
            raise ValueError("Enter a numeric message UID.")
        mark_read = bool(parameters.get("mark_read", True))

        with self._imap() as client:
            self._select(client, folder, readonly=not mark_read)
            status, data = client.uid("FETCH", uid, "(FLAGS BODY.PEEK[])")
            if status != "OK" or not data or not isinstance(data[0], tuple):
                raise ValueError(f"Message {uid} was not found in '{folder}'.")
            meta, raw_bytes = data[0][0], data[0][1]
            flags = _extract_flags(meta)
            if mark_read and "\\Seen" not in flags:
                client.uid("STORE", uid, "+FLAGS", "(\\Seen)")
                flags.add("\\Seen")

        msg = BytesParser(policy=policy.default).parsebytes(raw_bytes)
        text_parts = []
        html_parts = []
        attachments = []

        if msg.is_multipart():
            for part in msg.walk():
                if part.is_multipart():
                    continue
                disposition = (part.get_content_disposition() or "").lower()
                filename = part.get_filename()
                ctype = (part.get_content_type() or "application/octet-stream").lower()
                if disposition == "attachment" or filename:
                    payload = part.get_payload(decode=True) or b""
                    attachments.append({
                        "filename": _decode_header_value(filename) or "attachment",
                        "content_type": ctype,
                        "size": len(payload),
                    })
                elif ctype == "text/plain":
                    text_parts.append(_decode_payload(part))
                elif ctype == "text/html":
                    html_parts.append(_decode_payload(part))
        else:
            ctype = (msg.get_content_type() or "text/plain").lower()
            if ctype == "text/html":
                html_parts.append(_decode_payload(msg))
            else:
                text_parts.append(_decode_payload(msg))

        text_body = "\n".join(text_parts)[:MAX_BODY_CHARS]
        html_body = "\n".join(html_parts)[:MAX_BODY_CHARS]
        message = {
            "uid": uid,
            "folder": folder,
            "from": _decode_header_value(msg.get("From")),
            "to": _decode_header_value(msg.get("To")),
            "cc": _decode_header_value(msg.get("Cc")),
            "subject": _decode_header_value(msg.get("Subject")) or "(No subject)",
            "date": _format_iso_date(msg.get("Date")),
            "message_id": (msg.get("Message-ID") or "").strip(),
            "in_reply_to": (msg.get("In-Reply-To") or "").strip(),
            "references": (msg.get("References") or "").strip(),
            "seen": "\\Seen" in flags,
            "flagged": "\\Flagged" in flags,
            "text_body": text_body,
            "html_body": html_body,
            "attachments": attachments,
        }
        return {
            "message": message,
            "uid": uid,
            "from": message["from"],
            "subject": message["subject"],
            "date": message["date"],
        }

    def _send_email(self, parameters):
        to_raw = (parameters.get("to") or "").strip()
        cc_raw = (parameters.get("cc") or "").strip()
        bcc_raw = (parameters.get("bcc") or "").strip()
        subject = (parameters.get("subject") or "").strip()
        body = parameters.get("body") or ""
        is_html = bool(parameters.get("is_html", False))
        in_reply_to = (parameters.get("in_reply_to") or "").strip()
        references = (parameters.get("references") or "").strip()

        to_list = _parse_addresses(to_raw)
        if not to_list:
            raise ValueError("Enter at least one valid recipient email address.")
        if not subject:
            raise ValueError("Subject is required.")

        msg = EmailMessage()
        sender = formataddr((self.settings["display_name"], self.settings["email_address"])) if self.settings["display_name"] else self.settings["email_address"]
        message_id = make_msgid(domain=self.settings["email_address"].split("@")[-1])
        msg["From"] = sender
        msg["To"] = to_raw
        if cc_raw:
            msg["Cc"] = cc_raw
        msg["Subject"] = subject
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = message_id
        if in_reply_to:
            msg["In-Reply-To"] = in_reply_to
        if references:
            msg["References"] = references
        msg.set_content(str(body), subtype="html" if is_html else "plain", charset="utf-8")

        recipients = to_list + _parse_addresses(cc_raw) + _parse_addresses(bcc_raw)
        with self._smtp() as client:
            client.send_message(msg, from_addr=self.settings["email_address"], to_addrs=recipients)

        self.context.emit("email_sent", {"to": to_raw, "subject": subject, "message_id": message_id})
        return {"sent": True, "message_id": message_id, "to": to_raw, "subject": subject}

    def _update_flags(self, parameters):
        folder = (parameters.get("folder") or self.settings["default_folder"]).strip() or "INBOX"
        uid = str(parameters.get("uid") or "").strip()
        if not uid.isdigit():
            raise ValueError("Enter a numeric message UID.")
        seen = parameters.get("seen")
        flagged = parameters.get("flagged")

        with self._imap() as client:
            self._select(client, folder, readonly=False)
            if seen is True:
                client.uid("STORE", uid, "+FLAGS", "(\\Seen)")
            elif seen is False:
                client.uid("STORE", uid, "-FLAGS", "(\\Seen)")
            if flagged is True:
                client.uid("STORE", uid, "+FLAGS", "(\\Flagged)")
            elif flagged is False:
                client.uid("STORE", uid, "-FLAGS", "(\\Flagged)")
            status, data = client.uid("FETCH", uid, "(FLAGS)")
            if status != "OK" or not data or not data[0]:
                raise ValueError(f"Message {uid} was not found in '{folder}'.")
            meta = data[0][0] if isinstance(data[0], tuple) else data[0]
            flags = _extract_flags(meta)

        return {"uid": uid, "seen": "\\Seen" in flags, "flagged": "\\Flagged" in flags}

    def _delete_message(self, parameters):
        folder = (parameters.get("folder") or self.settings["default_folder"]).strip() or "INBOX"
        uid = str(parameters.get("uid") or "").strip()
        if not uid.isdigit():
            raise ValueError("Enter a numeric message UID.")
        permanent = bool(parameters.get("permanent", False))

        with self._imap() as client:
            selected = self._select(client, folder, readonly=False)
            trash_folder = None
            if not permanent and selected.lower().split("/")[-1] not in {"trash", "deleted", "deleted items"}:
                _, folder_data = client.list()
                for line in folder_data or []:
                    parsed = _parse_folder_line(line)
                    if not parsed:
                        continue
                    if "\\Trash" in parsed["flags"] or parsed["name"].lower().split("/")[-1] in {"trash", "deleted", "deleted items"}:
                        trash_folder = parsed["name"]
                        break
            if trash_folder and trash_folder != selected:
                status, _ = client.uid("COPY", uid, _quote_mailbox(trash_folder))
                if status != "OK":
                    raise RuntimeError(f"Could not move message {uid} to {trash_folder}.")
            client.uid("STORE", uid, "+FLAGS", "(\\Deleted)")
            client.expunge()

        return {"deleted": True, "uid": uid}

    def _check_inbox(self):
        folder = self.settings["default_folder"]
        with self._imap() as client:
            selected = self._select(client, folder, readonly=True)
            _, validity = client.response("UIDVALIDITY")
            uid_validity = validity[0] if validity else None
            unseen_uids = self._uid_search(client, "UNSEEN")
            all_uids = sorted(self._uid_search(client, "ALL"), key=int)
            unread_count = len(unseen_uids)
            latest_uid = all_uids[-1] if all_uids else ""
            baseline = self._last_seen_uid is None or uid_validity != self._uid_validity
            new_uids = [] if baseline else [uid for uid in all_uids if int(uid) > self._last_seen_uid]
            header_uids = new_uids or ([latest_uid] if latest_uid else [])
            headers = self._fetch_headers(client, header_uids)
            if len(headers) != len(header_uids):
                raise RuntimeError("Could not fetch inbox headers. Try again.")
            latest = headers[-1] if headers else None

        if not self._stop.is_set():
            self._publish_inbox_summary(selected, unread_count, latest)
        if baseline:
            self._uid_validity = uid_validity
            self._last_seen_uid = int(latest_uid or 0)
        for message in headers if new_uids else []:
            if self._stop.is_set():
                break
            self.context.emit("email_received", {
                "uid": message["uid"],
                "from": message["from"],
                "subject": message["subject"],
                "date": message["date"],
                "snippet": "",
                "folder": selected,
            })
            self._last_seen_uid = int(message["uid"])

        return {
            "unread_count": unread_count,
            "latest_from": latest["from"] if latest else "",
            "latest_subject": latest["subject"] if latest else "",
            "latest_date": latest["date"] if latest else "",
            "folder": selected,
            "new_email": bool(new_uids),
        }

    def _test_connection(self):
        with self._imap() as imap:
            imap.noop()
        with self._smtp() as smtp:
            smtp.noop()
        return {
            "imap_ok": True,
            "smtp_ok": True,
            "provider": self.settings["provider"],
            "email_address": self.settings["email_address"],
            "imap_host": self.settings["imap_host"],
            "smtp_host": self.settings["smtp_host"],
        }
