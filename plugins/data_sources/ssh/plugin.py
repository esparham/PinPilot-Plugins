"""Execute remote commands using the system OpenSSH client."""
import subprocess
from pathlib import Path


class SSH:
    def __init__(self, options, context):
        self.options = options
        self.context = context

    def run(self, name, parameters):
        host = self.options['host'].strip()
        user = self.options['username'].strip()
        if not host or host.startswith('-') or any(char.isspace() or char == '@' for char in host):
            raise ValueError('Enter a valid SSH hostname or IP address')
        if not user or any(char.isspace() or char == '@' for char in user):
            raise ValueError('Enter a valid SSH username')
        timeout = self.options['timeout_seconds']
        command = ['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
                   '-o', 'ClearAllForwardings=yes', '-o', f'ConnectTimeout={timeout}',
                   '-p', str(self.options['port']), '-l', user]
        if self.options['identity_file']:
            command.extend(['-i', str(Path(self.options['identity_file']).expanduser()), '-o', 'IdentitiesOnly=yes'])
        if self.options['known_hosts_file']:
            command.extend(['-o', 'UserKnownHostsFile=' + str(Path(self.options['known_hosts_file']).expanduser())])
        command.extend(['--', host, 'true' if name == 'test_connection' else parameters['command']])
        try:
            response = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                                      text=True, errors='replace', timeout=timeout)
        except FileNotFoundError:
            raise ValueError('OpenSSH client is not installed') from None
        except subprocess.TimeoutExpired:
            raise ValueError('SSH command timed out') from None
        result = {'exit_code': response.returncode, 'ok': response.returncode == 0,
                  'stdout': response.stdout[:100000], 'stderr': response.stderr[:100000]}
        self.context.publish(result)
        return result


def open_device(kind, options, context):
    return SSH(options, context)
