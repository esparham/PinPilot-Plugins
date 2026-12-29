"""Write a typed point to the InfluxDB 2.x write API."""

import math
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx


def escaped(value, special):
    if not value or any(char in value for char in "\r\n"):
        raise ValueError("Names and tag values must be nonempty and fit on one line.")
    return "".join("\\" + char if char in special else char for char in value)


def field_value(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int) and -(2**63) <= value < 2**63:
        return f"{value}i"
    if isinstance(value, float) and math.isfinite(value):
        return repr(value)
    if isinstance(value, str) and not any(char in value for char in "\r\n"):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    raise ValueError("Field values must be strings, booleans, finite numbers, or signed 64-bit integers.")


def encode_point(measurement, fields, tags, timestamp, decimal_fields=()):
    if not fields:
        raise ValueError("Provide at least one field.")
    if measurement.startswith("#"):
        raise ValueError("A measurement cannot start with #.")
    series = escaped(measurement, "\\ ,")
    special = "\\ ,="
    for key, value in sorted(tags.items()):
        if not isinstance(value, str):
            raise ValueError("Tag values must be strings.")
        series += f",{escaped(key, special)}={escaped(value, special)}"
    numeric_fields = dict(fields)
    for key in decimal_fields:
        value = fields.get(key)
        if type(value) not in (int, float):
            raise ValueError("Decimal field names must refer to numeric fields.")
        try:
            numeric_fields[key] = float(value)
        except OverflowError:
            raise ValueError("Decimal field is outside the supported numeric range.") from None
    values = ",".join(f"{escaped(key, special)}={field_value(value)}"
                      for key, value in sorted(numeric_fields.items()))
    if not timestamp:
        return f"{series} {values}"
    try:
        instant = datetime.fromisoformat(timestamp.removesuffix("Z") + "+00:00"
                                        if timestamp.endswith("Z") else timestamp)
        if instant.utcoffset() is None:
            raise ValueError
        delta = instant - datetime(1970, 1, 1, tzinfo=timezone.utc)
        micros = (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds
        if not -9223372036854775 <= micros <= 9223372036854775:
            raise ValueError
    except (ValueError, OverflowError):
        raise ValueError("Enter a timestamp with a time zone in InfluxDB's supported date range.") from None
    return f"{series} {values} {micros}"


class InfluxDB:
    def __init__(self, options, context):
        self.options = options
        self.context = context
        self.url = options["url"].strip().rstrip("/")
        address = urlsplit(self.url)
        if (address.scheme not in {"http", "https"} or not address.hostname
                or address.username is not None or address.query or address.fragment):
            raise ValueError("Enter an InfluxDB HTTP or HTTPS base URL.")

    def request(self, method, path, **kwargs):
        try:
            response = httpx.request(method, self.url + path, timeout=5, trust_env=False, **kwargs)
        except httpx.HTTPError:
            raise RuntimeError("Could not reach InfluxDB.") from None
        if not response.is_success:
            raise RuntimeError(f"InfluxDB returned HTTP {response.status_code}.")
        return response

    def run(self, name, parameters):
        if name == "check_health":
            response = self.request("GET", "/health")
            try:
                status = response.json().get("status")
            except (ValueError, AttributeError):
                status = None
            if status != "pass":
                raise RuntimeError("InfluxDB did not report a passing health check.")
            return {"ok": True}
        measurement = parameters["measurement"].strip()
        point = encode_point(measurement, parameters["fields"], parameters.get("tags") or {},
                             parameters.get("timestamp", "").strip(), parameters.get("decimal_fields", ()))
        self.request("POST", "/api/v2/write", content=point.encode("utf-8"),
                     params={"org": self.options["organization"], "bucket": self.options["bucket"],
                             "precision": "us"},
                     headers={"Authorization": f"Token {self.options['token']}",
                              "Content-Type": "text/plain; charset=utf-8"})
        result = {"written": True, "measurement": measurement}
        self.context.publish(result)
        return result


def open_device(kind, options, context):
    return InfluxDB(options, context)
