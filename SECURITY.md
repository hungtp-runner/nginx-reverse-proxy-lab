# Security boundaries

This lab binds host ports only to 127.0.0.1. It is not intended for a public
interface, production ingress, Docker Desktop network edge or an untrusted host.
The backend publishes no ports. Container isolation is not an authorization
boundary against other users who control Docker on the same machine.

The wrapper always uses the local Unix Docker socket, scopes Compose to this
project and checks existing container ownership before operating. It never
mounts the Docker socket into containers. Access to Docker on the controller is
privileged; use only a trusted controller and repository/configuration.

Containers use read-only root filesystems, dropped capabilities, no-new-privileges,
bounded resources and tmpfs writable paths. UID/GID follow the invoking user;
running the wrapper as root would also run container processes as root. The
verified setup used a non-root controller user. These settings do not constitute
a sandbox for hostile NGINX configuration or backend code.

Certificates, their private keys and random demo credentials are generated under
ignored local/. Never commit them, trust the self-signed certificate globally,
reuse the credential outside this lab or publish local/ as an artifact. The
two-day certificate is intentionally short-lived. No ACME/public certificate
issuance, certificate rotation service or secret manager is implemented.

Forwarding metadata is overwritten for a direct-client edge. Do not blindly
reuse this policy behind a CDN/load balancer: define trusted proxy ranges,
restore real client identity explicitly and test spoofing boundaries there.
The backend echo headers are test instrumentation and must not be shipped in
a production application. Authorization is stripped before this demo backend.

Access logs omit query strings, Authorization and Cookie values, but paths and
upstream addresses can still be sensitive. NGINX error logs can include full
request lines, including query strings. Do not treat the lab logging format as
complete PII/secret redaction; restrict log access/retention and never send real
credentials in URLs.

No WAF, rate-limit/flood resistance, authentication lockout, HSTS preload policy,
public network isolation proof, container CVE scan, OCSP policy or full TLS audit
is claimed. Never run exploit payloads against external/company endpoints to
validate this portfolio. Report issues using only synthetic local evidence.
