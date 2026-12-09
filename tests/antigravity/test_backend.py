import argparse
import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
import backend
import client_registry

class BackendTests(unittest.TestCase):
    def test_routes_and_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            args = argparse.Namespace(data_dir=folder, provider='antigravity', command='usage-check')
            with patch('providers.antigravity_quota.quota_command', return_value={'ok': True}) as call:
                self.assertTrue(backend.execute(args, datetime.now(timezone.utc))['ok'])
                self.assertEqual(call.call_args.args[0], Path(folder).resolve() / 'providers' / 'antigravity')
            args.command = 'status'
            self.assertEqual(backend.execute(args, datetime.now(timezone.utc)), {'active': False, 'reason': 'unsupported'})
            for command in ('ui-status', 'client-list', 'monitor-check', 'review-status', 'review-run'):
                args.command = command
                self.assertFalse(backend.execute(args, datetime.now(timezone.utc))['ok'])

    def test_missing_client(self):
        with tempfile.TemporaryDirectory() as folder:
            args = argparse.Namespace(data_dir=folder, provider='antigravity', command='usage-check')
            with patch('client_registry.discover', return_value=[]):
                result = backend.execute(args, datetime.now(timezone.utc))
            self.assertFalse(result['ok'])
            self.assertIn('Antigravity CLI', result['note'])

    def test_discovery(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            binary = root / 'agy' / 'bin' / 'agy.exe'
            binary.parent.mkdir(parents=True)
            binary.touch()
            with patch.dict('os.environ', {'LOCALAPPDATA': folder}):
                found = client_registry.discover(home=root, which=lambda _: None, provider='antigravity', platform_name='win32')
            self.assertEqual(found[0]['binary_path'], str(binary.resolve()))
            self.assertEqual(found[0]['label'], 'Antigravity CLI')
            self.assertEqual(client_registry.discover(home=root, which=lambda _: None, provider='antigravity', platform_name='linux'), [])
            with self.assertRaises(client_registry.ClientError):
                client_registry.descriptor(binary, 'cli-path', 'x', provider='antigravity', platform_name='darwin')

    def test_path_and_mac_discovery(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            binary = root / 'agy.exe'
            binary.touch()
            with patch.dict('os.environ', {'LOCALAPPDATA': str(root / 'missing')}):
                self.assertEqual(client_registry.discover(home=root, which=lambda _: str(binary), provider='antigravity', platform_name='win32')[0]['binary_path'], str(binary.resolve()))
            mac = root / '.local' / 'bin' / 'agy'
            mac.parent.mkdir(parents=True)
            mac.touch()
            with patch('os.access', return_value=True):
                self.assertEqual(client_registry.discover(home=root, which=lambda _: None, provider='antigravity', platform_name='darwin')[0]['binary_path'], str(mac.resolve()))
                wrong = root / 'wrong'
                wrong.touch()
                self.assertEqual(client_registry.discover(home=root, which=lambda _: str(wrong), provider='antigravity', platform_name='darwin'), [client_registry.descriptor(mac, 'cli-path', 'Antigravity CLI', provider='antigravity', platform_name='darwin')])

    def test_generic_exception_and_rejected_commands(self):
        with tempfile.TemporaryDirectory() as folder:
            for command in backend.COMMANDS:
                if command == 'usage-check':
                    continue
                with self.subTest(command=command), patch('sys.stdout', new_callable=io.StringIO) as output:
                    backend.main([command, '--provider', 'antigravity', '--data-dir', folder])
                    result = json.loads(output.getvalue())
                    self.assertFalse(result.get('ok', result.get('active', False)))
            with patch('backend.execute', side_effect=ValueError('user@example.invalid')), patch('sys.stdout', new_callable=io.StringIO) as output:
                backend.main(['ui-status', '--provider', 'antigravity', '--data-dir', folder])
                result = json.loads(output.getvalue())
                self.assertIn('Antigravity CLI', result['detail'])
                self.assertNotIn('user@example.invalid', output.getvalue())
