"""Email client DAV operations."""

from __future__ import annotations
from datetime import datetime, timezone
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import formatdate, make_msgid
import imaplib
import re
import time
from urllib.parse import urljoin
from uuid import uuid4
import xml.etree.ElementTree as ET
import httpx
from parsing import (
    MAX_BODY_CHARS, _decode_header_value, _format_iso_date, _quote_mailbox, _extract_uid, _decode_payload,
    _escape_dav_value, _parse_ics_events, _parse_vcard, _format_ics_dt,
)


class DavActions:
    def _dav_request(self, method, url, *, body=None, depth=None, content_type="application/xml; charset=utf-8"):
        self._require_password()
        headers = {}
        if depth is not None:
            headers["Depth"] = str(depth)
        if body is not None:
            headers["Content-Type"] = content_type
        with httpx.Client(
            auth=(self.settings["username"], self.settings["password"]),
            timeout=15.0,
            follow_redirects=True,
        ) as client:
            resp = client.request(method, url, content=body, headers=headers)
        if resp.status_code in (401, 403):
            raise ValueError("Calendar/Contacts authentication failed. Check your credentials or app password.")
        if resp.status_code >= 400:
            detail = resp.text.strip()[:200] or f"{method} {resp.url}"
            raise RuntimeError(f"DAV request failed ({resp.status_code}): {detail}")
        return resp

    def _discover_dav_collection(self, base_url, kind):
        if not base_url:
            raise ValueError(f"No {kind} URL configured for this provider. Use Custom IMAP / SMTP server to set a {kind} URL.")
        home_prop = "calendar-home-set" if kind == "CalDAV" else "addressbook-home-set"
        home_ns = "urn:ietf:params:xml:ns:caldav" if kind == "CalDAV" else "urn:ietf:params:xml:ns:carddav"
        target_tag = "calendar" if kind == "CalDAV" else "addressbook"

        candidates = [base_url]
        well_known = urljoin(base_url, "/.well-known/caldav" if kind == "CalDAV" else "/.well-known/carddav")
        if well_known not in candidates:
            candidates.append(well_known)
        if kind == "CardDAV" and "yahoo.com" in base_url.lower():
            user = self.settings["username"]
            for suffix in (f"/dav/{user}/Contacts/", f"/dav/{user}/"):
                candidate = urljoin(base_url, suffix)
                if candidate not in candidates:
                    candidates.append(candidate)

        propfind_principal = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<d:propfind xmlns:d="DAV:" xmlns:c="' + home_ns + '">'
            f'<d:prop><d:current-user-principal/><d:resourcetype/><c:{home_prop}/></d:prop>'
            '</d:propfind>'
        )
        resp = None
        last_err = None
        for candidate in candidates:
            try:
                resp = self._dav_request("PROPFIND", candidate, body=propfind_principal, depth=0)
                break
            except RuntimeError as exc:
                last_err = exc
        if resp is None:
            raise last_err
        root = ET.fromstring(resp.text)

        def find_href(element, tag_suffix):
            for node in element.iter():
                if node.tag.endswith("}" + tag_suffix) or node.tag == tag_suffix:
                    for child in node.iter():
                        if (child.tag.endswith("}href") or child.tag == "href") and child.text:
                            return urljoin(str(resp.url), child.text.strip())
            return ""

        def has_resourcetype(element, wanted):
            for rt in element.iter():
                if rt.tag.endswith("}resourcetype") or rt.tag == "resourcetype":
                    for child in rt:
                        if child.tag.endswith("}" + wanted) or child.tag == wanted:
                            return True
            return False

        if has_resourcetype(root, target_tag):
            return str(resp.url)

        home_url = find_href(root, home_prop)
        if not home_url:
            principal_url = find_href(root, "current-user-principal")
            if principal_url:
                p_body = (
                    '<?xml version="1.0" encoding="utf-8"?>'
                    '<d:propfind xmlns:d="DAV:" xmlns:c="' + home_ns + '">'
                    f'<d:prop><c:{home_prop}/></d:prop>'
                    '</d:propfind>'
                )
                p_resp = self._dav_request("PROPFIND", principal_url, body=p_body, depth=0)
                home_url = find_href(ET.fromstring(p_resp.text), home_prop)

        list_url = home_url or base_url
        list_body = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/><d:displayname/></d:prop></d:propfind>'
        )
        l_resp = self._dav_request("PROPFIND", list_url, body=list_body, depth=1)
        l_root = ET.fromstring(l_resp.text)
        for response_el in l_root.iter():
            if not (response_el.tag.endswith("}response") or response_el.tag == "response"):
                continue
            if has_resourcetype(response_el, target_tag):
                for child in response_el:
                    if (child.tag.endswith("}href") or child.tag == "href") and child.text:
                        return urljoin(str(l_resp.url), child.text.strip())
        return list_url

    def _list_notes(self):
        folder = self.settings["notes_folder"]
        with self._imap() as client:
            status, _ = client.select(_quote_mailbox(folder), readonly=True)
            if status != "OK":
                return {"notes": [], "folder": folder}
            uids = self._uid_search(client, "ALL")
            uids.reverse()
            uids = uids[:100]
            if not uids:
                return {"notes": [], "folder": folder}
            status, data = client.uid("FETCH", ",".join(uids), "(FLAGS BODY.PEEK[])")
            if status != "OK" or not data:
                return {"notes": [], "folder": folder}
            notes = []
            for entry in data:
                if not isinstance(entry, tuple) or len(entry) < 2:
                    continue
                uid = _extract_uid(entry[0])
                if not uid:
                    continue
                msg = BytesParser(policy=policy.default).parsebytes(entry[1])
                body = ""
                if msg.is_multipart():
                    for part in msg.walk():
                        if not part.is_multipart() and (part.get_content_type() or "").lower() == "text/plain":
                            body = _decode_payload(part)
                            break
                else:
                    body = _decode_payload(msg)
                notes.append({
                    "uid": uid,
                    "title": _decode_header_value(msg.get("Subject")) or "(Untitled note)",
                    "date": _format_iso_date(msg.get("Date")),
                    "body": body[:MAX_BODY_CHARS],
                })
            order = {uid: idx for idx, uid in enumerate(uids)}
            notes.sort(key=lambda item: order.get(item["uid"], 0))
            return {"notes": notes, "folder": folder}

    def _save_note(self, parameters):
        folder = self.settings["notes_folder"]
        title = (parameters.get("title") or "").strip()
        body = str(parameters.get("body") or "")
        old_uid = str(parameters.get("uid") or "").strip()
        if not title:
            raise ValueError("Note title is required.")

        msg = EmailMessage()
        msg["From"] = self.settings["email_address"]
        msg["Subject"] = title
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain=self.settings["email_address"].split("@")[-1])
        msg["X-Uniform-Type-Identifier"] = "com.apple.mail-note"
        msg.set_content(body, subtype="plain", charset="utf-8")

        with self._imap() as client:
            status, _ = client.select(_quote_mailbox(folder), readonly=False)
            if status != "OK":
                client.create(_quote_mailbox(folder))
                status, _ = client.select(_quote_mailbox(folder), readonly=False)
                if status != "OK":
                    raise RuntimeError(f"Could not open or create notes folder '{folder}'.")
            app_status, _ = client.append(_quote_mailbox(folder), "(\\Seen)", imaplib.Time2Internaldate(time.time()), msg.as_bytes())
            if app_status != "OK":
                raise RuntimeError("Could not save note to IMAP folder.")
            if old_uid.isdigit():
                client.uid("STORE", old_uid, "+FLAGS", "(\\Deleted)")
                client.expunge()
        return {"saved": True, "title": title}

    def _delete_note(self, parameters):
        folder = self.settings["notes_folder"]
        uid = str(parameters.get("uid") or "").strip()
        if not uid.isdigit():
            raise ValueError("Enter a numeric note UID.")
        with self._imap() as client:
            self._select(client, folder, readonly=False)
            client.uid("STORE", uid, "+FLAGS", "(\\Deleted)")
            client.expunge()
        return {"deleted": True, "uid": uid}

    def _list_events(self):
        cal_url = self._discover_dav_collection(self.settings.get("caldav_url", ""), "CalDAV")
        report_body = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
            '<d:prop><d:getetag/><c:calendar-data/></d:prop>'
            '<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT"/></c:comp-filter></c:filter>'
            '</c:calendar-query>'
        )
        resp = self._dav_request("REPORT", cal_url, body=report_body, depth=1)
        root = ET.fromstring(resp.text)
        events = []
        for response_el in root.iter():
            if not (response_el.tag.endswith("}response") or response_el.tag == "response"):
                continue
            href = ""
            cal_data = ""
            for child in response_el.iter():
                if (child.tag.endswith("}href") or child.tag == "href") and child.text and not href:
                    href = urljoin(str(resp.url), child.text.strip())
                elif (child.tag.endswith("}calendar-data") or child.tag == "calendar-data") and child.text:
                    cal_data = child.text
            if cal_data:
                events.extend(_parse_ics_events(cal_data, href))
        events.sort(key=lambda item: item.get("start") or "")
        today_compact = datetime.now().strftime("%Y%m%d")
        today_count = sum(
            1 for ev in events
            if re.sub(r"[-:]", "", ev.get("start") or "").startswith(today_compact)
        )
        self.context.publish({"today_events_count": today_count})
        return {"events": events, "today_events_count": today_count, "calendar_url": cal_url}

    def _create_event(self, parameters):
        cal_url = self._discover_dav_collection(self.settings.get("caldav_url", ""), "CalDAV")
        summary = (parameters.get("summary") or "").strip()
        if not summary:
            raise ValueError("Event title is required.")
        dtstart = _format_ics_dt(parameters.get("start"))
        dtend_raw = (parameters.get("end") or "").strip()
        dtend = _format_ics_dt(dtend_raw) if dtend_raw else dtstart
        location = (parameters.get("location") or "").strip()
        description = (parameters.get("description") or "").strip()
        uid = str(uuid4())
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//PinPilot//EmailClient//EN",
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{dtstart}",
            f"DTEND:{dtend}",
            f"SUMMARY:{_escape_dav_value(summary)}",
        ]
        if location:
            lines.append(f"LOCATION:{_escape_dav_value(location)}")
        if description:
            lines.append(f"DESCRIPTION:{_escape_dav_value(description)}")
        lines.extend(["END:VEVENT", "END:VCALENDAR", ""])
        href = cal_url.rstrip("/") + f"/{uid}.ics"
        self._dav_request("PUT", href, body="\r\n".join(lines), content_type="text/calendar; charset=utf-8")
        return {"created": True, "uid": uid, "href": href}

    def _delete_event(self, parameters):
        href = (parameters.get("href") or "").strip()
        if not href:
            raise ValueError("Event URL is required.")
        self._dav_request("DELETE", href)
        return {"deleted": True}

    def _list_contacts(self):
        book_url = self._discover_dav_collection(self.settings.get("carddav_url", ""), "CardDAV")
        report_body = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<c:addressbook-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:carddav">'
            '<d:prop><d:getetag/><c:address-data/></d:prop>'
            '<c:filter/>'
            '</c:addressbook-query>'
        )
        contacts = []
        try:
            resp = self._dav_request("REPORT", book_url, body=report_body, depth=1)
            root = ET.fromstring(resp.text)
            for response_el in root.iter():
                if not (response_el.tag.endswith("}response") or response_el.tag == "response"):
                    continue
                href = ""
                addr_data = ""
                for child in response_el.iter():
                    if (child.tag.endswith("}href") or child.tag == "href") and child.text and not href:
                        href = urljoin(str(resp.url), child.text.strip())
                    elif (child.tag.endswith("}address-data") or child.tag == "address-data") and child.text:
                        addr_data = child.text
                if addr_data:
                    contacts.extend(_parse_vcard(addr_data, href))
        except RuntimeError as exc:
            if not any(code in str(exc) for code in ("(400)", "(405)", "(501)")):
                raise
            prop_body = (
                '<?xml version="1.0" encoding="utf-8"?>'
                '<d:propfind xmlns:d="DAV:"><d:prop><d:getcontenttype/><d:resourcetype/></d:prop></d:propfind>'
            )
            p_resp = self._dav_request("PROPFIND", book_url, body=prop_body, depth=1)
            p_root = ET.fromstring(p_resp.text)
            base_path = str(p_resp.url).rstrip("/")
            for response_el in p_root.iter():
                if not (response_el.tag.endswith("}response") or response_el.tag == "response"):
                    continue
                href = ""
                ctype = ""
                for child in response_el.iter():
                    if (child.tag.endswith("}href") or child.tag == "href") and child.text and not href:
                        href = urljoin(str(p_resp.url), child.text.strip())
                    elif (child.tag.endswith("}getcontenttype") or child.tag == "getcontenttype") and child.text:
                        ctype = child.text.strip().lower()
                if not href or href.rstrip("/") == base_path:
                    continue
                if not (href.lower().endswith(".vcf") or "vcard" in ctype):
                    continue
                vcard_resp = self._dav_request("GET", href, content_type="text/vcard; charset=utf-8")
                contacts.extend(_parse_vcard(vcard_resp.text, href))
        contacts.sort(key=lambda item: (item.get("name") or item.get("email") or "").lower())
        return {"contacts": contacts, "addressbook_url": book_url}

    def _save_contact(self, parameters):
        book_url = self._discover_dav_collection(self.settings.get("carddav_url", ""), "CardDAV")
        name = (parameters.get("name") or "").strip()
        if not name:
            raise ValueError("Contact name is required.")
        email_addr = (parameters.get("email") or "").strip()
        phone = (parameters.get("phone") or "").strip()
        org = (parameters.get("org") or "").strip()
        note = (parameters.get("note") or "").strip()
        uid = str(uuid4())
        lines = [
            "BEGIN:VCARD",
            "VERSION:3.0",
            f"UID:{uid}",
            f"FN:{_escape_dav_value(name)}",
        ]
        if email_addr:
            lines.append(f"EMAIL;TYPE=INTERNET:{_escape_dav_value(email_addr)}")
        if phone:
            lines.append(f"TEL;TYPE=CELL:{_escape_dav_value(phone)}")
        if org:
            lines.append(f"ORG:{_escape_dav_value(org)}")
        if note:
            lines.append(f"NOTE:{_escape_dav_value(note)}")
        lines.extend(["END:VCARD", ""])
        href = book_url.rstrip("/") + f"/{uid}.vcf"
        self._dav_request("PUT", href, body="\r\n".join(lines), content_type="text/vcard; charset=utf-8")
        return {"saved": True, "uid": uid, "href": href}

    def _delete_contact(self, parameters):
        href = (parameters.get("href") or "").strip()
        if not href:
            raise ValueError("Contact URL is required.")
        self._dav_request("DELETE", href)
        return {"deleted": True}
