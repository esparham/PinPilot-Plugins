"""Email provider defaults and connection settings."""

from __future__ import annotations

PROVIDER_PRESETS = {
    "gmail": {
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
        "imap_security": "ssl",
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 465,
        "smtp_security": "ssl",
        "caldav_url": "",
        "carddav_url": "",
    },
    "outlook": {
        "imap_host": "outlook.office365.com",
        "imap_port": 993,
        "imap_security": "ssl",
        "smtp_host": "smtp.office365.com",
        "smtp_port": 587,
        "smtp_security": "starttls",
        "caldav_url": "",
        "carddav_url": "",
    },
    "yahoo": {
        "imap_host": "imap.mail.yahoo.com",
        "imap_port": 993,
        "imap_security": "ssl",
        "smtp_host": "smtp.mail.yahoo.com",
        "smtp_port": 465,
        "smtp_security": "ssl",
        "caldav_url": "https://caldav.calendar.yahoo.com/",
        "carddav_url": "https://carddav.address.yahoo.com/",
    },
    "icloud": {
        "imap_host": "imap.mail.me.com",
        "imap_port": 993,
        "imap_security": "ssl",
        "smtp_host": "smtp.mail.me.com",
        "smtp_port": 587,
        "smtp_security": "starttls",
        "caldav_url": "https://caldav.icloud.com/",
        "carddav_url": "https://contacts.icloud.com/",
    },
    "fastmail": {
        "imap_host": "imap.fastmail.com",
        "imap_port": 993,
        "imap_security": "ssl",
        "smtp_host": "smtp.fastmail.com",
        "smtp_port": 465,
        "smtp_security": "ssl",
        "caldav_url": "https://caldav.fastmail.com/dav/calendars/",
        "carddav_url": "https://carddav.fastmail.com/dav/addressbooks/",
    },
    "zoho": {
        "imap_host": "imap.zoho.com",
        "imap_port": 993,
        "imap_security": "ssl",
        "smtp_host": "smtp.zoho.com",
        "smtp_port": 465,
        "smtp_security": "ssl",
        "caldav_url": "https://calendar.zoho.com/caldav/",
        "carddav_url": "https://contacts.zoho.com/carddav/",
    },
}


def resolve_server_settings(options):
    provider = (options.get("provider") or "gmail").strip().lower()
    email_address = (options.get("email_address") or "").strip()
    if not email_address or "@" not in email_address:
        raise ValueError("Enter a valid email address.")
    if provider == "custom":
        imap_host = (options.get("imap_host") or "").strip()
        smtp_host = (options.get("smtp_host") or "").strip()
        if not imap_host:
            raise ValueError("IMAP host is required for custom settings.")
        if not smtp_host:
            raise ValueError("SMTP host is required for custom settings.")
        return {
            "provider": provider,
            "email_address": email_address,
            "display_name": (options.get("display_name") or "").strip(),
            "username": (options.get("username") or "").strip() or email_address,
            "password": options.get("password") or "",
            "imap_host": imap_host,
            "imap_port": int(options.get("imap_port") or 993),
            "imap_security": (options.get("imap_security") or "ssl").strip().lower(),
            "smtp_host": smtp_host,
            "smtp_port": int(options.get("smtp_port") or 465),
            "smtp_security": (options.get("smtp_security") or "ssl").strip().lower(),
            "default_folder": (options.get("default_folder") or "INBOX").strip() or "INBOX",
            "notes_folder": (options.get("notes_folder") or "Notes").strip() or "Notes",
            "caldav_url": (options.get("caldav_url") or "").strip(),
            "carddav_url": (options.get("carddav_url") or "").strip(),
        }
    preset = PROVIDER_PRESETS.get(provider)
    if preset is None:
        raise ValueError(f"Unsupported email provider: {provider}")
    return {
        "provider": provider,
        "email_address": email_address,
        "display_name": (options.get("display_name") or "").strip(),
        "username": (options.get("username") or "").strip() or email_address,
        "password": options.get("password") or "",
        "default_folder": (options.get("default_folder") or "INBOX").strip() or "INBOX",
        "notes_folder": (options.get("notes_folder") or "Notes").strip() or "Notes",
        **preset,
    }
