from backend.runtime import service as main

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_pressed_event_runs_a_workflow(self):
        button = self.device("button", pins=[17])
        led = self.device("led", pins=[18])
        self.publish_workflow(button, "pressed", led, "on")
        self.request("POST", f"devices/{button}/simulate", json={"value": True})
        self.wait_for(lambda: main.manager.describe(led)["value"] == 1.0)
