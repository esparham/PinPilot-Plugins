# Home Assistant

Add a Home Assistant data source with the URL of an existing Home Assistant server and a long-lived access token from the Home Assistant user profile. The token grants the access of that user. Use HTTPS when PinPilot reaches Home Assistant over an untrusted network.

- **Load entities** lists entity IDs, names, and states. Filter by name or ID, then select an entity or enter its ID directly.
- **Read entity** returns the state, attributes, and last update time. Home Assistant represents states as strings.
- **Call service** accepts a service such as `light.turn_on`, an optional entity ID, and a JSON object for extra service data. An entered entity ID also supplies the target for the service.

All three actions work in workflows. For example, connect a GPIO button press to **Call service**, set the service to `light.turn_on`, and choose `light.workshop` as the target.

[Home Assistant REST API](https://contributors.home-assistant.io/core/internals/rest-api/)
