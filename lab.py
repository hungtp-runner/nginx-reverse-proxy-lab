"""Local Docker-only NGINX lab. Never connects to company hosts or remote Docker."""

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / 'local'
PROJECT = 'portfolio-nginx-lab'
DOCKER = ['docker', '--host', 'unix:///var/run/docker.sock']


class LabError(ValueError):
    pass


def run(argv, stdin=None, timeout=60):
    environment = dict(os.environ, LAB_UID=str(os.getuid()), LAB_GID=str(os.getgid()))
    for name in ('DOCKER_CONTEXT', 'DOCKER_HOST', 'DOCKER_TLS_VERIFY', 'DOCKER_CERT_PATH'):
        environment.pop(name, None)
    result = subprocess.run(argv, cwd=ROOT, input=stdin, text=True, capture_output=True,
                            timeout=timeout, env=environment)
    if result.returncode:
        # Never echo stdin, credentials or a potentially sensitive command line.
        raise LabError('Command failed; inspect local service logs or tool availability.')
    return result.stdout


def compose(*args):
    # Do not adopt or remove a same-named lab launched from another directory.
    identifiers = run(DOCKER + ['ps', '-a', '--filter', 'label=com.docker.compose.project=' + PROJECT,
                               '--format', '{{.ID}}']).split()
    for identifier in identifiers:
        labels = json.loads(run(DOCKER + ['inspect', '--format', '{{json .Config.Labels}}', identifier]))
        require(labels.get('com.docker.compose.project.working_dir') == str(ROOT),
                'A same-named project belongs to another directory; refusing to operate')
    return run(DOCKER + ['compose', '--project-name', PROJECT, '-f', str(ROOT / 'compose.yml'), *args])


def initialize():
    # Refuse to rotate existing credentials implicitly.
    if LOCAL.exists():
        raise LabError('local/ already exists; preserve or move it before explicit reinitialization.')
    (LOCAL / 'tls').mkdir(parents=True, mode=0o700)
    (LOCAL / 'auth').mkdir(mode=0o700)
    os.chmod(LOCAL, 0o700)
    previous_umask = os.umask(0o077)
    try:
        run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-sha256', '-days', '2',
             '-noenc', '-subj', '/CN=app.example.test',
             '-addext', 'subjectAltName=DNS:app.example.test,DNS:admin.example.test',
             '-addext', 'basicConstraints=critical,CA:FALSE',
             '-keyout', str(LOCAL / 'tls/server.key'), '-out', str(LOCAL / 'tls/server.crt')])
        password = secrets.token_urlsafe(24)
        encoded = run(['openssl', 'passwd', '-6', '-stdin'], stdin=password + '\n').strip()
        (LOCAL / 'auth/htpasswd').write_text('admin:' + encoded + '\n')
        (LOCAL / 'admin-password.txt').write_text(password + '\n')
    finally:
        os.umask(previous_umask)
    print('Generated ignored, private lab credentials under local/. No system trust store was changed.')


def request(path='/', host='app.example.test', http=False, auth=False, headers=(), data=None, extra=()):
    if host not in ('app.example.test', 'admin.example.test', 'unknown.example.test'):
        raise LabError('Only synthetic lab hostnames are permitted')
    if not path.startswith('/') or '\n' in path or '\r' in path:
        raise LabError('Invalid lab URL path')
    port = 8080 if http else 8443
    argv = ['curl', '--silent', '--show-error', '--noproxy', '*', '--max-time', '8',
            '--resolve', f'{host}:{port}:127.0.0.1', '--dump-header', '-',
            '--write-out', '\nLAB_VERSION:%{http_version}\nLAB_CODE:%{http_code}\n']
    if not http:
        argv += ['--cacert', str(LOCAL / 'tls/server.crt')]
    for header in headers:
        argv += ['--header', header]
    stdin = None
    if auth:
        if data is not None:
            raise LabError('This lab helper does not combine auth config and stdin request bodies')
        password = (LOCAL / 'admin-password.txt').read_text().strip()
        if not re.fullmatch(r'[A-Za-z0-9_-]+', password):
            raise LabError('Invalid generated credential format')
        argv += ['--config', '-']
        stdin = f'user = "admin:{password}"\n'
    if data is not None:
        argv += ['--data-binary', '@-', '--header', 'Expect:']
        stdin = data
    argv += list(extra) + [f'{"http" if http else "https"}://{host}:{port}{path}']
    return parse_response(run(argv, stdin=stdin, timeout=15))


def parse_response(text):
    match = re.fullmatch(r'(?s)(.*)\nLAB_VERSION:([^\n]+)\nLAB_CODE:(\d{3})\n', text)
    if not match:
        raise LabError('Malformed local HTTP probe result')
    message, version, code = match.groups()
    raw_headers, body = message.split('\n\n', 1)
    headers = {}
    for line in raw_headers.splitlines()[1:]:
        key, value = line.split(':', 1)
        headers[key.lower()] = value.strip()
    return {'status': int(code), 'version': version, 'headers': headers, 'body': body}


def require(condition, message):
    if not condition:
        raise LabError(message)


def ready():
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        try:
            if request('/healthz')['status'] == 200:
                return
        except (LabError, ValueError, OSError):
            pass
        time.sleep(0.5)
    raise LabError('Proxy did not become ready')


def smoke():
    response = request(extra=['--http2'])
    require(response['status'] == 200 and response['version'] == '2', 'HTTP/2 or backend response failed')
    require(response['body'] == 'portfolio-backend\n', 'Unexpected backend content')
    secure = response['headers']
    require(secure.get('strict-transport-security') == 'max-age=300', 'Missing lab HSTS')
    require(secure.get('x-content-type-options') == 'nosniff', 'Missing nosniff')
    require(secure.get('x-frame-options') == 'DENY', 'Missing framing policy')
    require(secure.get('referrer-policy') == 'no-referrer', 'Missing referrer policy')
    require('/' not in secure.get('server', ''), 'NGINX version exposed in Server header')
    require(re.fullmatch(r'[a-f0-9]{32}', secure.get('x-request-id', '')), 'Missing generated request ID')
    redirect = request('/demo?key=value', http=True)
    require(redirect['status'] == 308 and redirect['headers'].get('location') ==
            'https://app.example.test:8443/demo?key=value', 'Unexpected redirect')
    require(request(http=True, host='unknown.example.test')['status'] == 421, 'Unknown HTTP host accepted')
    require(request(headers=['Host: unknown.example.test'])['status'] == 421, 'Unknown HTTPS Host accepted')
    unauthorized = request(host='admin.example.test')
    require(unauthorized['status'] == 401 and 'www-authenticate' in unauthorized['headers'], 'Admin route is not gated')
    require(unauthorized['headers'].get('x-content-type-options') == 'nosniff', 'Error response lost security headers')
    require(request(host='admin.example.test', auth=True)['status'] == 200, 'Generated Basic Auth failed')
    forwarded = request(headers=['X-Forwarded-For: 203.0.113.250', 'X-Real-IP: 203.0.113.250',
                                 'X-Forwarded-Proto: http', 'Forwarded: for=203.0.113.250',
                                 'X-Request-ID: client-chosen', 'Authorization: Bearer lab-synthetic'])['headers']
    require('203.0.113.250' not in forwarded.get('x-lab-forwarded-for', ''), 'Spoofed forwarding chain was trusted')
    require(forwarded.get('x-lab-forwarded-for') == forwarded.get('x-lab-real-ip') and
            bool(forwarded.get('x-lab-real-ip')), 'Missing edge identity')
    require(forwarded.get('x-lab-forwarded-proto') == 'https', 'Forwarded scheme was not overwritten')
    require(forwarded.get('x-lab-forwarded-host') == 'app.example.test', 'Forwarded host mismatch')
    require(forwarded.get('x-lab-forwarded-port') == '8443', 'Forwarded port mismatch')
    require(forwarded.get('x-lab-request-id') == forwarded.get('x-request-id'), 'Client controlled request ID')
    require('x-lab-authorization' not in forwarded and 'x-lab-forwarded' not in forwarded,
            'Untrusted credentials or Forwarded header reached backend')
    require(request(data='x' * (1024 * 1024 + 1))['status'] == 413, 'Body limit not enforced')
    for version in ('1.2', '1.3'):
        require(request(extra=['--tlsv' + version, '--tls-max', version])['status'] == 200,
                'TLS version negotiation failed')
    print('PASS: HTTP/2, TLS 1.2/1.3, redirect, auth, headers, forwarding boundary and body limit.')


def fault_test():
    require(request()['status'] == 200, 'Start from a healthy lab before fault injection')
    try:
        compose('stop', 'backend')
        response = request()
        require(response['status'] == 503 and response['body'] == '{"error":"upstream_unavailable"}\n',
                'Backend failure was not converted to a generic 503')
        require(response['headers'].get('x-content-type-options') == 'nosniff', '503 lost security headers')
        require(request('/healthz')['status'] == 200, 'Proxy liveness incorrectly depends on backend')
    finally:
        compose('start', 'backend')
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if request()['status'] == 200:
            print('PASS: backend failure -> generic 503; backend restart -> 200.')
            return
        time.sleep(0.5)
    raise LabError('Backend did not recover')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['init', 'up', 'validate', 'smoke', 'fault-test', 'reload', 'down'])
    command = parser.parse_args(argv).command
    try:
        if command == 'init':
            initialize()
        elif command == 'up':
            require((LOCAL / 'tls/server.key').is_file() and (LOCAL / 'auth/htpasswd').is_file(), 'Run init first')
            compose('up', '-d', '--wait', '--wait-timeout', '40')
            ready()
            print('Lab ready on 127.0.0.1:8080 and 127.0.0.1:8443.')
        elif command in ('validate', 'reload'):
            compose('exec', '-T', 'proxy', 'nginx', '-t')
            if command == 'reload':
                compose('exec', '-T', 'proxy', 'nginx', '-s', 'reload')
                ready()
            print('PASS: configuration validated' + (' before graceful reload.' if command == 'reload' else '.'))
        elif command == 'smoke':
            smoke()
        elif command == 'fault-test':
            fault_test()
        else:
            compose('down')
            print('Removed only this Compose project containers/network; local credentials preserved.')
        return 0
    except (LabError, OSError, ValueError, AttributeError, subprocess.TimeoutExpired):
        print('Lab check failed; inspect local logs and prerequisites. Credentials are not printed.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
