import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import call, patch

import lab


RESPONSE = 'HTTP/2 200\nServer: nginx\nX-Request-ID: demo\n\nbody\n\nLAB_VERSION:2\nLAB_CODE:200\n'


class LabTests(unittest.TestCase):
    def test_response_parser(self):
        response = lab.parse_response(RESPONSE)
        self.assertEqual(response['status'], 200)
        self.assertEqual(response['version'], '2')
        self.assertEqual(response['headers']['x-request-id'], 'demo')
        self.assertEqual(response['body'], 'body\n')

    def test_missing_probe_markers_fail(self):
        with self.assertRaises(lab.LabError):
            lab.parse_response('partial network output')

    def test_runner_does_not_echo_failed_credentials(self):
        fake = subprocess.CompletedProcess([], 1, 'secret', 'secret')
        with patch('subprocess.run', return_value=fake), self.assertRaises(lab.LabError) as caught:
            lab.run(['tool', 'secret'], stdin='secret')
        self.assertNotIn('secret', str(caught.exception))

    def test_remote_docker_environment_is_removed(self):
        fake = subprocess.CompletedProcess([], 0, 'ok', '')
        with patch.dict('os.environ', {'DOCKER_HOST': 'tcp://remote.invalid:2375', 'DOCKER_CONTEXT': 'remote'}), \
                patch('subprocess.run', return_value=fake) as process:
            lab.run(['tool'])
        self.assertNotIn('DOCKER_HOST', process.call_args.kwargs['env'])
        self.assertNotIn('DOCKER_CONTEXT', process.call_args.kwargs['env'])

    def test_compose_uses_only_local_socket_and_scoped_project(self):
        with patch('lab.run', side_effect=['', 'ok']) as runner:
            self.assertEqual(lab.compose('down'), 'ok')
        argv = runner.call_args.args[0]
        self.assertEqual(argv[:3], ['docker', '--host', 'unix:///var/run/docker.sock'])
        self.assertIn(lab.PROJECT, argv)
        self.assertEqual(argv[-1], 'down')
        self.assertNotIn('--volumes', argv)

    def test_other_directory_project_is_not_adopted_or_removed(self):
        labels = {'com.docker.compose.project.working_dir': '/other/lab'}
        with patch('lab.run', side_effect=['container-id\n', json.dumps(labels)]) as runner, \
                self.assertRaises(lab.LabError):
            lab.compose('down')
        self.assertEqual(runner.call_count, 2)

    def test_owned_project_is_allowed(self):
        labels = {'com.docker.compose.project.working_dir': str(lab.ROOT)}
        with patch('lab.run', side_effect=['container-id\n', json.dumps(labels), 'ok']):
            self.assertEqual(lab.compose('exec', '-T', 'proxy', 'nginx', '-t'), 'ok')

    def test_untrusted_hostname_never_reaches_curl(self):
        with patch('lab.run') as runner, self.assertRaises(lab.LabError):
            lab.request(host='company.invalid')
        runner.assert_not_called()

    def test_invalid_url_path_is_rejected(self):
        for path in ('relative', '/test\nheader', '/test\rheader'):
            with self.subTest(path=path), patch('lab.run') as runner, self.assertRaises(lab.LabError):
                lab.request(path)
            runner.assert_not_called()

    def test_credentials_use_stdin_not_process_arguments(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'admin-password.txt').write_text('synthetic-secret\n')
            with patch('lab.LOCAL', Path(folder)), patch('lab.run', return_value=RESPONSE) as runner:
                lab.request(host='admin.example.test', auth=True)
            self.assertNotIn('synthetic-secret', ' '.join(runner.call_args.args[0]))
            self.assertIn('synthetic-secret', runner.call_args.kwargs['stdin'])

    def test_init_refuses_to_overwrite_existing_state(self):
        with tempfile.TemporaryDirectory() as folder, patch('lab.LOCAL', Path(folder)), patch('lab.run') as runner:
            with self.assertRaises(lab.LabError):
                lab.initialize()
            runner.assert_not_called()

    def test_invalid_config_blocks_reload(self):
        with patch('lab.compose', side_effect=lab.LabError('invalid config')) as compose, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(lab.main(['reload']), 1)
        self.assertEqual(compose.call_args_list, [call('exec', '-T', 'proxy', 'nginx', '-t')])

    def test_validation_precedes_graceful_reload(self):
        with patch('lab.compose') as compose, patch('lab.ready'), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(lab.main(['reload']), 0)
        self.assertEqual(compose.call_args_list, [call('exec', '-T', 'proxy', 'nginx', '-t'),
                                                call('exec', '-T', 'proxy', 'nginx', '-s', 'reload')])

    def test_fault_test_restores_backend_after_assertion_failure(self):
        with patch('lab.request', side_effect=[{'status': 200}, {'status': 418}]), \
                patch('lab.compose') as compose, self.assertRaises(lab.LabError):
            lab.fault_test()
        self.assertEqual(compose.call_args_list, [call('stop', 'backend'), call('start', 'backend')])

    def test_http2_probe_does_not_silently_accept_http11(self):
        with patch('lab.request', return_value={'status': 200, 'version': '1.1'}), self.assertRaises(lab.LabError):
            lab.smoke()


if __name__ == '__main__':
    unittest.main()
