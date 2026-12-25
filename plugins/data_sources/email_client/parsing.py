"""Email headers, mailbox replies, iCalendar, and vCard parsing."""

from __future__ import annotations
from datetime import datetime, timezone
from email.header import decode_header
from email.utils import parseaddr, parsedate_to_datetime
import re

MAX_BODY_CHARS = 250_000


LIST_LINE = re.compile(r'^\((?P<flags>[^)]*)\)\s+"?(?P<delim>[^"\s]+|NIL)"?\s+(?P<name>.+)$')


FLAGS_PATTERN = re.compile(r'FLAGS\s+\(([^)]*)\)')


UID_PATTERN = re.compile(r'UID\s+(\d+)')


FOLDER_PRIORITY = {
    "inbox": 0,
    "sent": 1,
    "sent mail": 1,
    "sent messages": 1,
    "drafts": 2,
    "archive": 3,
    "all mail": 3,
    "junk": 4,
    "spam": 4,
    "trash": 5,
    "deleted": 5,
    "deleted items": 5,
}


def _decode_header_value(raw):
    if not raw:
        return ""
    parts = []
    for chunk, charset in decode_header(str(raw)):
        if isinstance(chunk, bytes):
            encoding = charset or "utf-8"
            try:
                parts.append(chunk.decode(encoding, errors="replace"))
            except LookupError:
                parts.append(chunk.decode("utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts).strip()


def _format_iso_date(raw):
    if not raw:
        return ""
    try:
        return parsedate_to_datetime(raw).isoformat()
    except (TypeError, ValueError, IndexError):
        return str(raw).strip()


def _quote_mailbox(name):
    escaped = str(name).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _parse_folder_line(line):
    text = line.decode("utf-8", errors="replace") if isinstance(line, bytes) else str(line)
    match = LIST_LINE.match(text.strip())
    if not match:
        return None
    flags = [flag.strip() for flag in match.group("flags").split() if flag.strip()]
    name = match.group("name").strip()
    if name.startswith('"') and name.endswith('"') and len(name) >= 2:
        name = name[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return {"name": name, "flags": flags}


def _extract_flags(meta_bytes):
    text = meta_bytes.decode("utf-8", errors="replace") if isinstance(meta_bytes, bytes) else str(meta_bytes)
    match = FLAGS_PATTERN.search(text)
    if not match:
        return set()
    return {flag.strip() for flag in match.group(1).split() if flag.strip()}


def _extract_uid(meta_bytes):
    text = meta_bytes.decode("utf-8", errors="replace") if isinstance(meta_bytes, bytes) else str(meta_bytes)
    match = UID_PATTERN.search(text)
    return match.group(1) if match else ""


def _decode_payload(part):
    payload = part.get_payload(decode=True)
    if payload is None:
        raw = part.get_payload()
        return raw if isinstance(raw, str) else ""
    charset = part.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def _parse_addresses(value):
    if not value:
        return []
    items = []
    for part in str(value).split(","):
        _, addr = parseaddr(part.strip())
        if addr:
            items.append(addr)
    return items


def _unfold_dav_lines(text):
    return re.sub(r"\r?\n[ \t]", "", text or "")


def _unescape_dav_value(value):
    return (
        value.replace("\\n", "\n")
        .replace("\\N", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
    )


def _escape_dav_value(value):
    return (
        str(value or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _parse_ics_events(ics_text, href=""):
    lines = _unfold_dav_lines(ics_text).splitlines()
    events = []
    current = None
    for line in lines:
        if line == "BEGIN:VEVENT":
            current = {"href": href, "uid": "", "summary": "", "start": "", "end": "", "location": "", "description": ""}
        elif line == "END:VEVENT" and current is not None:
            if current["summary"] or current["uid"]:
                events.append(current)
            current = None
        elif current is not None and ":" in line:
            key_part, val = line.split(":", 1)
            prop = key_part.split(";", 1)[0].upper()
            val = _unescape_dav_value(val.strip())
            if prop == "UID":
                current["uid"] = val
            elif prop == "SUMMARY":
                current["summary"] = val
            elif prop == "DTSTART":
                current["start"] = val
            elif prop == "DTEND":
                current["end"] = val
            elif prop == "LOCATION":
                current["location"] = val
            elif prop == "DESCRIPTION":
                current["description"] = val
    return events


def _parse_vcard(vcf_text, href=""):
    lines = _unfold_dav_lines(vcf_text).splitlines()
    contacts = []
    current = None
    for line in lines:
        if line == "BEGIN:VCARD":
            current = {"href": href, "uid": "", "name": "", "email": "", "phone": "", "org": "", "note": ""}
        elif line == "END:VCARD" and current is not None:
            if current["name"] or current["email"] or current["phone"]:
                contacts.append(current)
            current = None
        elif current is not None and ":" in line:
            key_part, val = line.split(":", 1)
            prop = key_part.split(";", 1)[0].upper()
            val = _unescape_dav_value(val.strip())
            if prop == "UID":
                current["uid"] = val
            elif prop == "FN":
                current["name"] = val
            elif prop == "EMAIL" and not current["email"]:
                current["email"] = val
            elif prop == "TEL" and not current["phone"]:
                current["phone"] = val
            elif prop == "ORG":
                current["org"] = val.rstrip(";")
            elif prop == "NOTE":
                current["note"] = val
    return contacts


def _format_ics_dt(iso_str):
    raw = str(iso_str or "").strip()
    if not raw:
        raise ValueError("Start date/time is required.")
    if re.fullmatch(r"\d{8}(T\d{6}Z?)?", raw):
        return raw
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return dt.strftime("%Y%m%dT%H%M%S")
