"""Serial and USB UART communication through pySerial."""
from pathlib import Path


def resolve(kind, options):
    return {'resources': [{'type': 'os', 'path': str(Path(options['port']).resolve())}]}


class SerialUSB:
    def __init__(self, options, context):
        self.options = options
        self.context = context
        self.connection = None

    def connect(self):
        import serial
        if self.connection is None or not self.connection.is_open:
            self.connection = serial.Serial(self.options['port'], self.options['baud_rate'],
                                            bytesize=self.options['data_bits'], parity=self.options['parity'],
                                            stopbits=self.options['stop_bits'],
                                            rtscts=self.options['flow_control'] == 'rtscts',
                                            xonxoff=self.options['flow_control'] == 'xonxoff',
                                            timeout=self.options['timeout_seconds'],
                                            write_timeout=self.options['timeout_seconds'], exclusive=True)
        return self.connection

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def run(self, name, parameters):
        if name == 'list_ports':
            from serial.tools.list_ports import comports
            return {'ports': [{'port': port.device, 'description': port.description} for port in comports()]}
        if name == 'disconnect':
            self.close()
            self.context.publish({'connected': False})
            return {'connected': False}
        try:
            connection = self.connect()
            if name in {'write', 'exchange'}:
                data = parameters['data']
                payload = bytes.fromhex(data) if parameters['encoding'] == 'hex' else data.encode('utf-8')
                if parameters['encoding'] == 'text':
                    payload += {'none': b'', 'lf': b'\n', 'crlf': b'\r\n', 'cr': b'\r'}[parameters.get('line_ending', 'none')]
                if len(payload) > 65536:
                    raise ValueError('Serial write exceeds 65536 bytes')
                written = connection.write(payload)
                if name == 'write':
                    result = {'written': written}
                    self.context.publish({'connected': True, **result})
                    return result
            data = connection.read(parameters['max_bytes'])
            result = {'text': data.decode('utf-8', errors='replace'), 'hex': data.hex(), 'bytes_read': len(data)}
            self.context.publish({'connected': True, **result})
            return result
        except OSError:
            self.close()
            self.context.publish({'connected': False})
            raise


def open_device(kind, options, context):
    return SerialUSB(options, context)
