# Verification evidence

## Local run: 2026-12-16

- 15 unit tests passed with Python 3.12.3.
- Docker Engine 29.5.3 / Compose 5.1.4 ran the pinned NGINX 1.30.9-alpine image.
- Actual `nginx -t`, TLS/HTTP2/auth/header/body-limit smoke probes,
  backend-stop/recovery, graceful reload and post-reload smoke checks passed.
- Tests used generated lab credentials and loopback only, not company endpoints.

## What is checked

- Standard-library tests cover HTTP probe parsing, local/scoped Docker commands,
  remote-context removal, project ownership refusal, credential stdin handling,
  init overwrite refusal, validate-before-reload and fault-cleanup behavior.
- The local runtime uses the pinned NGINX image, generated self-signed certificate
  and random Basic Auth credential. Curl validates certificate trust/hostname,
  HTTP/2 negotiation, TLS 1.2/1.3 connections, redirects, host rejection, auth,
  security headers, forwarding trust and the 1 MiB body limit.
- Stopping/restarting the synthetic backend checks 503/recovery behavior while
  proxy liveness remains independent.
- A successful syntax check precedes a real graceful reload and another smoke run.

Unit tests are mocks for controller safety, not substitutes for runtime checks.
The syntax-failure/reload-blocking branch is unit-tested; no malformed config
was applied to a running proxy. Functional tests are not TLS/CVE exploit audits.

Reproduce the README command sequence on a supported local Docker host. GitHub
Actions runs that sequence with cleanup even after failure. Workflow presence
does not establish that a particular Actions run has passed.

## Not established

No company server, public service, firewall/NAT/DNS path, public CA, WAF, CDN,
production authentication integration or live VM cutover is tested here.
TLS 1.2/1.3 success and the configured protocol policy are not an exhaustive
cipher/protocol downgrade audit. The fault test covers connection refusal, not
slow or saturated upstreams. Image/package CVE scanning, load testing, certificate
rotation, disk/log pressure and dynamic-module compatibility need separate checks.
