"""Browse, read, upload, and manage files on an FTP or FTPS server."""
from __future__ import annotations

import base64
from contextlib import contextmanager
import ftplib
from io import BytesIO
import json
from pathlib import Path
import posixpath
import re
import ssl

MAX_READ_BYTES = 5_000_000
MAX_WRITE_BYTES = 5_000_000
MAX_DOWNLOAD_BYTES = 100_000_000
_UNIX_LIST_RE = re.compile(
    r"^(?P<perms>[dl\-cbps][rwxstST\-]{9})\s+"
    r"(?P<links>\d+)\s+"
    r"(?P<owner>\S+)\s+"
    r"(?P<group>\S+)\s+"
    r"(?P<size>\d+)\s+"
    r"(?P<month>[A-Za-z]{3})\s+(?P<day>\d{1,2})\s+(?P<time_or_year>[\d:]{4,5})\s+"
    r"(?P<name>.+)$"
)


class ImplicitFTP_TLS(ftplib.FTP_TLS):
    """FTP_TLS subclass that wraps the control socket in TLS immediately on connect."""

    def connect(self, host: str = "", port: int = 0, timeout: float = -999, source_address=None):
        if host != "":
            self.host = host
        if port > 0:
            self.port = port
        if timeout != -999:
            self.timeout = timeout
        if source_address is not None:
            self.source_address = source_address
        self.sock = self._create_socket()
        self.af = self.sock.family
        self.sock = self.context.wrap_socket(self.sock, server_hostname=self.host)
        self.file = self.sock.makefile("r", encoding=self.encoding)
        self.welcome = self.getresp()
        return self.welcome

    def _create_socket(self):
        import socket
        if self.timeout is not None and not self.timeout:
            raise ValueError("Non-blocking socket (timeout=0) is not supported")
        return socket.create_connection((self.host, self.port), self.timeout, self.source_address)


def _sanitize_remote_path(raw: str | None, base_path: str = "/") -> str:
    base = (base_path or "/").strip() or "/"
    if any(ch in base for ch in ("\r", "\n", "\0")):
        raise ValueError("Base directory contains invalid control characters")
    if not base.startswith("/"):
        base = "/" + base
    base = posixpath.normpath(base)

    value = (raw or "").strip()
    if any(ch in value for ch in ("\r", "\n", "\0")):
        raise ValueError("Remote path contains invalid control characters")
    if not value:
        return base
    if value.startswith("/"):
        return posixpath.normpath(value)
    return posixpath.normpath(posixpath.join(base, value))


def _format_mlsd_time(raw: str | None) -> str:
    if not raw or len(raw) < 14:
        return raw or ""
    return f"{raw[0:4]}-{raw[4:6]}-{raw[6:8]} {raw[8:10]}:{raw[10:12]}:{raw[12:14]}"


def _parse_list_line(line: str, parent: str) -> dict | None:
    match = _UNIX_LIST_RE.match(line.strip())
    if not match:
        return None
    name = match.group("name").strip()
    if name in {".", ".."}:
        return None
    kind_char = match.group("perms")[0]
    entry_type = "dir" if kind_char == "d" else "link" if kind_char == "l" else "file"
    if entry_type == "link" and " -> " in name:
        name = name.split(" -> ", 1)[0]
    size = int(match.group("size")) if entry_type == "file" else None
    modified = f"{match.group('month')} {match.group('day')} {match.group('time_or_year')}"
    return {
        "name": name,
        "path": posixpath.join(parent, name),
        "type": entry_type,
        "size": size,
        "modified": modified,
    }


def _sort_entries(entries: list[dict]) -> list[dict]:
    return sorted(entries, key=lambda item: (0 if item.get("type") == "dir" else 1, (item.get("name") or "").lower()))


class FTPClient:
    def __init__(self, options: dict, context):
        self.options = options
        self.context = context

    def _ssl_context(self) -> ssl.SSLContext:
        if self.options.get("verify_tls", True):
            return ssl.create_default_context()
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx

    @contextmanager
    def _connect(self):
        host = (self.options.get("host") or "").strip()
        if not host or any(ch.isspace() for ch in host):
            raise ValueError("Enter a valid FTP hostname or IP address")
        port = int(self.options.get("port") or 21)
        security = (self.options.get("security") or "ftps_explicit").strip()
        username = (self.options.get("username") or "anonymous").strip() or "anonymous"
        password = self.options.get("password") or ""
        timeout = int(self.options.get("timeout_seconds") or 15)
        passive = bool(self.options.get("passive", True))

        if security == "ftps_implicit":
            client: ftplib.FTP = ImplicitFTP_TLS(context=self._ssl_context())
        elif security == "ftps_explicit":
            client = ftplib.FTP_TLS(context=self._ssl_context())
        elif security == "ftp":
            client = ftplib.FTP()
        else:
            raise ValueError(f"Unsupported security mode: {security}")

        try:
            client.connect(host=host, port=port, timeout=timeout)
            if security == "ftps_explicit":
                client.auth()
            client.login(user=username, passwd=password)
            if security != "ftp":
                client.prot_p()
            client.set_pasv(passive)
            yield client
        except ftplib.all_errors as exc:
            raise ValueError(f"FTP error: {exc}") from None
        except OSError as exc:
            raise ValueError(f"Connection failed: {exc}") from None
        finally:
            try:
                client.quit()
            except Exception:
                try:
                    client.close()
                except Exception:
                    pass

    def _base_path(self) -> str:
        return _sanitize_remote_path(self.options.get("base_path") or "/", "/")

    def _list_entries(self, client: ftplib.FTP, target: str) -> list[dict]:
        entries: list[dict] = []
        try:
            for name, facts in client.mlsd(target):
                if name in {".", ".."}:
                    continue
                raw_type = (facts.get("type") or "").lower()
                if raw_type in {"cdir", "pdir"}:
                    continue
                entry_type = "dir" if raw_type == "dir" else "file" if raw_type == "file" else "unknown"
                size_raw = facts.get("size")
                size = int(size_raw) if size_raw is not None and str(size_raw).isdigit() else None
                entries.append({
                    "name": name,
                    "path": posixpath.join(target, name),
                    "type": entry_type,
                    "size": size,
                    "modified": _format_mlsd_time(facts.get("modify")),
                })
            return _sort_entries(entries)
        except ftplib.all_errors:
            pass

        lines: list[str] = []
        try:
            client.retrlines(f"LIST {target}", lines.append)
            for line in lines:
                parsed = _parse_list_line(line, target)
                if parsed:
                    entries.append(parsed)
            if entries or not lines:
                return _sort_entries(entries)
        except ftplib.all_errors:
            pass

        names = client.nlst(target)
        for item in names:
            name = posixpath.basename(item.rstrip("/"))
            if not name or name in {".", ".."}:
                continue
            entries.append({
                "name": name,
                "path": posixpath.join(target, name),
                "type": "unknown",
                "size": None,
                "modified": "",
            })
        return _sort_entries(entries)

    def run(self, name: str, parameters: dict | None = None):
        params = parameters or {}
        base = self._base_path()

        with self._connect() as client:
            if name == "test_connection":
                try:
                    client.cwd(base)
                    pwd = client.pwd()
                except ftplib.all_errors:
                    pwd = client.pwd()
                result = {
                    "ok": True,
                    "path": pwd,
                    "welcome": (client.welcome or "")[:2000],
                    "message": f"Connected to {self.options.get('host')} ({pwd})",
                }
            elif name == "list_directory":
                target = _sanitize_remote_path(params.get("path"), base)
                entries = self._list_entries(client, target)
                result = {
                    "ok": True,
                    "path": target,
                    "entries": entries,
                    "count": len(entries),
                }
            elif name == "read_file":
                target = _sanitize_remote_path(params.get("path"), base)
                if not params.get("path"):
                    raise ValueError("Remote file path is required")
                decode = (params.get("decode") or "text").strip().lower()
                buf = BytesIO()

                def _collect(chunk: bytes):
                    if buf.tell() + len(chunk) > MAX_READ_BYTES:
                        raise ValueError(f"File exceeds maximum readable size of {MAX_READ_BYTES} bytes")
                    buf.write(chunk)

                client.retrbinary(f"RETR {target}", _collect)
                raw = buf.getvalue()
                if decode == "base64":
                    contents: object = base64.b64encode(raw).decode("ascii")
                elif decode == "json":
                    contents = json.loads(raw.decode("utf-8"))
                else:
                    contents = raw.decode("utf-8", errors="replace")
                result = {
                    "ok": True,
                    "path": target,
                    "contents": contents,
                    "size": len(raw),
                }
            elif name == "write_file":
                if not params.get("path"):
                    raise ValueError("Remote file path is required")
                target = _sanitize_remote_path(params.get("path"), base)
                raw_contents = params.get("contents")
                if raw_contents is None:
                    raise ValueError("File contents are required")
                encoding = (params.get("encoding") or "utf-8").strip().lower()
                if encoding == "base64":
                    payload = base64.b64decode(str(raw_contents), validate=True)
                else:
                    payload = str(raw_contents).encode("utf-8")
                if len(payload) > MAX_WRITE_BYTES:
                    raise ValueError(f"File exceeds maximum upload size of {MAX_WRITE_BYTES} bytes")
                client.storbinary(f"STOR {target}", BytesIO(payload))
                result = {
                    "ok": True,
                    "path": target,
                    "size": len(payload),
                    "message": f"Uploaded {len(payload)} bytes to {target}",
                }
            elif name == "make_directory":
                if not params.get("path"):
                    raise ValueError("Remote directory path is required")
                target = _sanitize_remote_path(params.get("path"), base)
                created = client.mkd(target)
                result = {
                    "ok": True,
                    "path": created or target,
                    "message": f"Created directory {created or target}",
                }
            elif name == "rename":
                if not params.get("from_path") or not params.get("to_path"):
                    raise ValueError("Both source and destination paths are required")
                from_path = _sanitize_remote_path(params.get("from_path"), base)
                to_path = _sanitize_remote_path(params.get("to_path"), base)
                client.rename(from_path, to_path)
                result = {
                    "ok": True,
                    "path": to_path,
                    "message": f"Renamed {from_path} to {to_path}",
                }
            elif name == "delete_file":
                if not params.get("path"):
                    raise ValueError("Remote file path is required")
                target = _sanitize_remote_path(params.get("path"), base)
                client.delete(target)
                result = {
                    "ok": True,
                    "path": target,
                    "message": f"Deleted {target}",
                }
            elif name == "delete_directory":
                if not params.get("path"):
                    raise ValueError("Remote directory path is required")
                target = _sanitize_remote_path(params.get("path"), base)
                client.rmd(target)
                result = {
                    "ok": True,
                    "path": target,
                    "message": f"Removed directory {target}",
                }
            elif name == "download_file":
                remote_raw = params.get("remote_path") or params.get("path")
                if not remote_raw:
                    raise ValueError("Remote file path is required")
                target = _sanitize_remote_path(remote_raw, base)
                filename = posixpath.basename(target)
                if not filename or filename in {".", ".."}:
                    raise ValueError("Remote path must point to a file")
                raw_local = (params.get("local_path") or "").strip()
                default_dir = (self.options.get("download_dir") or "").strip()
                if not raw_local:
                    if not default_dir:
                        raise ValueError("Specify a destination path or configure a default download directory")
                    dest = Path(default_dir).expanduser() / filename
                elif raw_local.endswith(("/", "\\")) or Path(raw_local).expanduser().is_dir():
                    dest = Path(raw_local).expanduser() / filename
                else:
                    dest = Path(raw_local).expanduser()
                overwrite = bool(params.get("overwrite", True))
                if dest.exists() and not overwrite:
                    raise ValueError(f"Destination file already exists: {dest}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                written = 0
                with dest.open("wb") as handle:
                    def _write_chunk(chunk: bytes):
                        nonlocal written
                        written += len(chunk)
                        if written > MAX_DOWNLOAD_BYTES:
                            raise ValueError(f"File exceeds maximum download size of {MAX_DOWNLOAD_BYTES} bytes")
                        handle.write(chunk)

                    client.retrbinary(f"RETR {target}", _write_chunk)
                result = {
                    "ok": True,
                    "path": target,
                    "local_path": str(dest),
                    "size": written,
                    "message": f"Downloaded {written} bytes to {dest}",
                }
            else:
                raise ValueError(f"Unknown FTP action: {name}")

        self.context.publish(result)
        return result


def open_device(kind, options, context):
    return FTPClient(options, context)
