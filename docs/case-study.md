# Sanitized operational case study

## Source and boundary

This project is informed by the author's existing reverse-proxy audit and patch
notes. Those notes record real operational work, but are not copied into this
repository because they contain internal hostnames, IPs, service topology and
recovery targets. This write-up preserves the method without that inventory.

The source notes record these activities:

- Read active vhost configuration, compare DNS exposure and backend TCP status,
  and distinguish app login, proxy authentication, proxy access restrictions and
  backend failure. TCP reachability was not treated as proof of app health.
- Clean up confirmed stale vhosts and revalidate the active configuration.
- Assess enabled HTTP/2 exposure against a version-specific security advisory.
- Stage an upgraded VM clone before cutover, preserve the previous instance as
  a rollback target, and avoid simultaneous ownership of the service address.
- Rebuild a custom dynamic module against the upgraded NGINX ABI, then check
  syntax, service state, HTTP/2 and expected authentication behavior after cutover.

These are historical records, not actions performed by the portfolio test run.
No original domain/backend list, production certificate, account, VMID, exact
recovery command or business-impact metric is published here. The new lab does
not reproduce the VM cutover or custom-module build.

## What this portfolio demonstrates now

The runtime lab reconstructs the smaller reusable part: a TLS/HTTP2 proxy with
synthetic public/admin hosts, explicit header trust, error behavior, logging,
validate-before-reload and a bounded backend fault/recovery exercise. Tests use
only a local Docker project and loopback requests; no original endpoint is probed.

An HTTP 200 alone does not establish auth, TLS or backend correctness. Tests check
protocol negotiation, response/forwarding behavior and error paths separately.
The [verification record](verification.md) distinguishes mocked safety checks,
actual local runtime behavior and unverified production concerns.

## Upstream references used for the lab

- [NGINX security advisories](https://nginx.org/en/security_advisories.html): review current affected/fixed ranges rather than treating a historical patched version as permanently safe.
- [HTTP/2 module](https://nginx.org/en/docs/http/ngx_http_v2_module.html): explicit `http2 on` configuration and ALPN requirements.
- [Proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html): header handling, timeout and upstream-error behavior.

The exact lab image is pinned by digest. No exploit, vulnerability-free-image or
comprehensive hardening claim follows from successful functional tests.
