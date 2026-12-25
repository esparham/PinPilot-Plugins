"""Discover BLE peripherals and read or write GATT characteristics."""
import asyncio


class BluetoothLE:
    def __init__(self, options, context):
        self.options = options
        self.context = context

    async def perform(self, name, parameters):
        from bleak import BleakClient, BleakScanner

        if name == 'scan':
            devices = await BleakScanner.discover(timeout=self.options['timeout_seconds'], return_adv=True)
            return {'devices': [{'address': device.address, 'name': device.name or advertisement.local_name or '',
                                 'rssi': advertisement.rssi} for device, advertisement in devices.values()]}
        address = self.options['address'].strip()
        if not address:
            raise ValueError('Configure a Bluetooth device address first')
        async with BleakClient(address, timeout=self.options['timeout_seconds']) as client:
            if name == 'services':
                return {'services': [{'uuid': service.uuid, 'characteristics': [
                    {'uuid': char.uuid, 'properties': char.properties} for char in service.characteristics]}
                    for service in client.services]}
            characteristic = parameters['characteristic']
            if name == 'write':
                data = bytes.fromhex(parameters['hex'])
                await client.write_gatt_char(characteristic, data, response=parameters['response'])
                return {'written': len(data)}
            data = await client.read_gatt_char(characteristic)
            return {'hex': data.hex(), 'text': data.decode('utf-8', errors='replace'), 'bytes_read': len(data)}

    def run(self, name, parameters):
        async def bounded():
            return await asyncio.wait_for(self.perform(name, parameters), self.options['timeout_seconds'] + 2)
        result = asyncio.run(bounded())
        self.context.publish(result)
        return result


def open_device(kind, options, context):
    return BluetoothLE(options, context)
