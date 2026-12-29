"""Read entities and call services on a configured Home Assistant instance."""

import json
import re
from urllib.parse import urlsplit

import httpx


IDENTIFIER = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")


class HomeAssistant:
    def __init__(self, options, context):
        self.url = options["url"].strip().rstrip("/")
        self.token = options["token"].strip()
        address = urlsplit(self.url)
        if (address.scheme not in {"http", "https"} or not address.hostname
                or address.username is not None or address.query or address.fragment):
            raise ValueError("Enter a Home Assistant HTTP or HTTPS base URL.")
        self.context = context

    def request(self, method, path, **kwargs):
        try:
            response = httpx.request(method, f"{self.url}/api/{path}", timeout=5,
                                     headers={"Authorization": f"Bearer {self.token}"},
                                     trust_env=False, **kwargs)
        except httpx.HTTPError:
            raise RuntimeError("Could not reach Home Assistant.") from None
        if not response.is_success:
            raise RuntimeError(f"Home Assistant returned HTTP {response.status_code}.")
        try:
            payload = response.json()
            if len(json.dumps(payload)) > 1_500_000:
                raise RuntimeError("The Home Assistant response is too large for a PinPilot result.")
            return payload
        except ValueError:
            raise RuntimeError("Home Assistant returned invalid JSON.") from None

    def run(self, name, parameters):
        if name == "list_entities":
            entities = []
            for item in self.request("GET", "states"):
                attributes = item.get("attributes", {})
                entities.append({
                    "entity_id": item["entity_id"],
                    "name": attributes.get("friendly_name") or item["entity_id"],
                    "state": item["state"],
                })
            return {"entities": sorted(entities, key=lambda item: item["entity_id"])}

        entity = parameters.get("entity_id", "").strip()
        if name == "read_entity":
            if not IDENTIFIER.fullmatch(entity):
                raise ValueError("Enter an entity ID such as sensor.temperature.")
            item = self.request("GET", f"states/{entity}")
            result = {
                "entity_id": item["entity_id"],
                "state": item["state"],
                "attributes": item.get("attributes", {}),
                "last_updated": item.get("last_updated", ""),
            }
            self.context.publish({"entity_id": result["entity_id"], "state": result["state"]})
            return result

        service = parameters["service"].strip()
        if not IDENTIFIER.fullmatch(service):
            raise ValueError("Enter a service such as light.turn_on.")
        data = dict(parameters.get("data") or {})
        if entity:
            if not IDENTIFIER.fullmatch(entity):
                raise ValueError("Enter an entity ID such as light.workshop.")
            data["entity_id"] = entity
        domain, operation = service.split(".")
        changed = self.request("POST", f"services/{domain}/{operation}", json=data)
        return {"ok": True, "changed_entities": [item["entity_id"] for item in changed]}


def open_device(kind, options, context):
    return HomeAssistant(options, context)
