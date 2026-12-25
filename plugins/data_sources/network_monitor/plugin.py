"""Monitor ICMP reachability or a TCP service from the PinPilot host."""
import os
import re
import socket
import subprocess
import time


def check(options):
    host = options['host'].strip()
    if not host or host.startswith('-') or any(char.isspace() for char in host):
        raise ValueError('Enter a valid hostname or IP address')
    timeout = options['timeout_seconds']
    latency = None
    try:
        if options['method'] == 'tcp':
            start = time.monotonic()
            with socket.create_connection((host, options['port']), timeout=timeout):
                latency = (time.monotonic() - start) * 1000
        else:
            response = subprocess.run(['ping', '-n', '-c', '1', '-W', str(timeout), '--', host],
                                      capture_output=True, text=True, timeout=timeout + 1,
                                      env={**os.environ, 'LC_ALL': 'C'})
            if response.returncode == 0:
                match = re.search(r'time[=<]([\d.]+)', response.stdout)
                latency = float(match.group(1)) if match else None
                return {'online': True, 'latency_ms': latency}
    except (OSError, subprocess.TimeoutExpired) as exc:
        if isinstance(exc, FileNotFoundError):
            raise ValueError('ICMP monitoring requires the ping command') from None
    return {'online': latency is not None, 'latency_ms': round(latency, 2) if latency is not None else None}


class NetworkMonitor:
    def __init__(self, options, context):
        self.options = options
        self.context = context
        self.online = None

    def run(self, name, parameters):
        reading = check(self.options)
        online = reading['online']
        self.context.publish(reading)
        if self.online is not None and online != self.online:
            self.context.emit('online' if online else 'offline', reading)
        self.online = online
        return reading


def preview(kind, options):
    return check(options)


def open_device(kind, options, context):
    return NetworkMonitor(options, context)
