"""Read DHT11 and DHT22 sensors through Adafruit CircuitPython DHT."""



class DHTSensor:
    def __init__(self, model, context):
        self.context = context
        self.model = model
        self.sensor = None
        if not context.mock and context.access is None:
            import adafruit_dht
            import board

            driver = {"DHT11": adafruit_dht.DHT11, "DHT22": adafruit_dht.DHT22}[model]
            pin = getattr(board, f"D{context.pins[0]}")
            self.sensor = driver(pin, use_pulseio=False)

    def run(self, operation, inputs):
        if operation != "read":
            raise ValueError(f"Unknown DHT operation: {operation}")
        if self.context.access:
            reading, = self.context.access("dht_read", {"DATA": self.model}).values()
            self.context.publish_status({"value": reading})
            self.context.publish(reading)
            return reading
        if self.sensor is None:
            temperature, humidity = 22.0, 50.0
        else:
            temperature, humidity = self.sensor.temperature, self.sensor.humidity
        reading = {"temperature_c": temperature, "humidity_percent": humidity}
        self.context.publish_status({"value": reading})
        self.context.publish(reading)
        return reading

    def close(self):
        if self.sensor is not None:
            self.sensor.exit()


def open_device(kind, options, context):
    return DHTSensor(options["model"], context)
