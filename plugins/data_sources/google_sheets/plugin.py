"""Read and append spreadsheet values using OAuth 2.0 offline access."""

import json
import math
import re
from threading import Lock
from time import monotonic
from urllib.parse import quote

import httpx


TOKEN_URL = "https://oauth2.googleapis.com/token"
SHEETS_URL = "https://sheets.googleapis.com/v4/spreadsheets"


def request(client, method, url, operation, **kwargs):
    try:
        response = client.request(method, url, **kwargs)
    except httpx.HTTPError:
        raise RuntimeError(f"Could not reach Google during {operation}.") from None
    if not response.is_success:
        raise RuntimeError(f"Google returned HTTP {response.status_code} during {operation}.")
    try:
        return response.json()
    except ValueError:
        raise RuntimeError(f"Google returned invalid JSON during {operation}.") from None


class GoogleSheets:
    def __init__(self, options, context):
        self.options = options
        self.context = context
        self.lock = Lock()
        self.token = ""
        self.expires = 0.0
        self.spreadsheet = options["spreadsheet_id"].strip()
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", self.spreadsheet):
            raise ValueError("Enter the spreadsheet ID from its Google Sheets URL.")

    def authorization(self, client):
        with self.lock:
            if monotonic() >= self.expires:
                now = monotonic()
                result = request(client, "POST", TOKEN_URL, "OAuth token refresh", data={
                    "client_id": self.options["client_id"],
                    "client_secret": self.options["client_secret"],
                    "refresh_token": self.options["refresh_token"],
                    "grant_type": "refresh_token",
                })
                self.token = result["access_token"]
                self.expires = now + max(0, int(result["expires_in"]) - 60)
            return {"Authorization": f"Bearer {self.token}"}

    def run(self, name, parameters):
        cells = parameters["range"].strip()
        if not cells:
            raise ValueError("Enter a sheet or range in A1 notation.")
        url = f"{SHEETS_URL}/{self.spreadsheet}/values/{quote(cells, safe='')}"
        if name == "append_row":
            values = parameters["values"]
            if not values or any(type(value) not in (str, bool, int, float)
                                 or (type(value) is float and not math.isfinite(value))
                                 for value in values):
                raise ValueError("Provide a row of text, numeric, or boolean cells. Use empty text for a blank cell.")
        with httpx.Client(timeout=5, trust_env=False) as client:
            headers = self.authorization(client)
            if name == "read_rows":
                data = request(client, "GET", url, "reading cells", headers=headers,
                               params={"valueRenderOption": "UNFORMATTED_VALUE"})
                rows = data.get("values", [])
                if len(json.dumps(rows)) > 1_500_000:
                    raise ValueError("This range is too large for a PinPilot result. Read a smaller range.")
                result = {"range": data["range"], "rows": rows, "row_count": len(rows)}
            else:
                data = request(client, "POST", f"{url}:append", "appending a row", headers=headers,
                               params={"valueInputOption": parameters.get("input_mode", "RAW"),
                                       "insertDataOption": "INSERT_ROWS"}, json={"values": [values]})
                updates = data["updates"]
                result = {"range": updates["updatedRange"], "row_count": updates["updatedRows"]}
        self.context.publish({"range": result["range"], "row_count": result["row_count"]})
        return result


def open_device(kind, options, context):
    return GoogleSheets(options, context)
