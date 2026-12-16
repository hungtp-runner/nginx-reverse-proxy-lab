# NGINX Reverse Proxy Lab

A reproducible local lab for TLS termination, HTTP/2, protected admin routing,
forwarding-header trust and controlled maintenance. Built from operational
practices into a new, synthetic example: no company vhosts, certificates,
inventory exports or repository history are included.

Unlike a configuration-only example, this lab can run syntax checks, real HTTPS
smoke tests, backend-stop/recovery tests and validate-before-graceful-reload checks.
It is not an Internet deployment, WAF, vulnerability scanner or compliance baseline.

## Architecture

```mermaid
flowchart LR
  Client[Local curl client] -->|127.0.0.1:8080 / 8443| Proxy[NGINX TLS + HTTP/2 edge]
  Proxy --> App[app.example.test]
  Proxy --> Auth[admin.example.test / Basic Auth]
  App --> Backend[Synthetic backend on internal network]
  Auth --> Backend
  Proxy --> Log[JSON access log + generated request ID]
  Backend -. failure .-> Error[Generic 503 / proxy liveness stays 200]
```

Only the proxy publishes ports, bound to loopback. The backend has no host port
and joins an internal Docker network; the proxy also joins an edge network for
host port publishing. TLS ends at the proxy; backend HTTP is deliberately
unencrypted inside the lab. No claim of end-to-end encryption is made.

## Run locally

Prerequisites: Linux with the local Docker socket `/var/run/docker.sock`, Docker
Compose, Python 3.10+, OpenSSL 3 and curl built with HTTP/2. Ports 8080/8443 must be
free. The wrapper deliberately ignores remote Docker context/host environment
settings; it does not manage remote Docker daemons.

```bash
python3 -m unittest discover -s tests -v
python3 lab.py init
python3 lab.py up
python3 lab.py validate
python3 lab.py smoke
python3 lab.py fault-test
python3 lab.py reload
python3 lab.py smoke
python3 lab.py down
```

`init` generates a two-day self-signed lab certificate and a random Basic Auth
credential under ignored, private `local/`. Nothing is installed in the system
trust store. Client probes trust the explicit certificate with `--cacert`, never
`--insecure`; `--resolve` avoids public DNS/hosts-file edits.
The generated admin username is `admin`; its password stays in
`local/admin-password.txt` and is passed to curl on stdin, not command arguments.

The script supplies the invoking UID/GID to Compose so containers can read the
private lab files. Only run one copy of this fixed-name lab per Docker host.
The wrapper refuses to adopt containers with the same project name but another
working directory. `down` removes this project's containers/networks, not images
or local credentials. To regenerate expired credentials, stop the lab and move
`local/` to a secure location outside the repo before explicitly reinitializing.

## What is exercised

- HTTP-to-HTTPS redirect preserves path/query for known hosts; unknown hosts reject.
- HTTP/2 is negotiated, not silently accepted as HTTP/1.1. TLS 1.2 and 1.3 connect.
- Basic Auth challenges unauthenticated admin requests and accepts the generated credential.
- Security headers remain present on authentication/upstream errors.
- The first-edge proxy overwrites client forwarding/request-ID metadata, strips
  `Forwarded` and removes upstream `Authorization`.
- A body larger than 1 MiB receives 413.
- Stopping this lab backend produces a generic 503; restarting restores 200.
- `nginx -t` must succeed before the wrapper sends a graceful reload signal.

`/healthz` is proxy **liveness**, not backend/application readiness. `/` exercises
the backend. Basic Auth is a lab access gate, not a replacement for application
authorization/SSO. Stripping upstream Authorization is deliberate for this
synthetic app; applications requiring bearer-token forwarding need another
explicit trust policy and tests.

## Image and evidence boundaries

Compose pins NGINX 1.30.9-alpine by image digest for reproducibility. The pin is a
tested artifact, not a promise that all image packages are vulnerability-free.
Review upstream advisories and refresh/retest the digest as part of maintenance.

See [verification](docs/verification.md), [maintenance/rollback](docs/operations.md),
[sanitized operational case study](docs/case-study.md) and [security](SECURITY.md).
Historical operational notes and this lab's runtime results are separate evidence;
no availability/time-saving metric or current production remediation is claimed.

## Author

Tran Phu Hung · [hungtp-runner](https://github.com/hungtp-runner)
