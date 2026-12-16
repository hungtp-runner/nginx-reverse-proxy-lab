# Maintenance, troubleshooting and rollback

## Local lab changes

1. Start from a known-good committed config/image and a passing smoke test.
2. Save the image digest/config revision and a sanitized expected-response list.
3. Edit only the synthetic lab configuration.
4. Run `python3 lab.py validate`. Invalid config must block `reload`.
5. Run `python3 lab.py reload`, then smoke and backend fault/recovery tests.
6. Compare JSON access logs, status, protocol, latency fields and error logs.

The wrapper validates before reload and stops on validation failure. This is not
atomic against another operator editing config between validation and reload.
It does not automatically roll back a valid but semantically incorrect config.
On a bad change, restore the specific known-good config files with a deliberate
reviewed edit, validate, reload and smoke again. Do not reset an entire dirty repo.

If a local image update fails, use the previous reviewed digest/config together
and recreate only this lab's services. Dynamic NGINX modules, if introduced,
must be rebuilt/tested against the chosen NGINX binary; they are not included here.
Never downgrade blindly to a release with known vulnerabilities merely to make
a health check green. A security exception/temporary mitigation is a separate
decision from restoring availability.

## Read-only diagnostics

```bash
docker --host unix:///var/run/docker.sock compose -p portfolio-nginx-lab -f compose.yml ps
docker --host unix:///var/run/docker.sock compose -p portfolio-nginx-lab -f compose.yml logs --tail 50 proxy
docker --host unix:///var/run/docker.sock compose -p portfolio-nginx-lab -f compose.yml exec -T proxy nginx -V
```

Commands above target the local lab only. Review logs locally; do not upload real
credentials or unredacted operational output. `/healthz=200` while `/=503` means
the proxy is alive but its backend is unavailable. A 401 on the admin host is
the expected unauthenticated challenge, not proof of backend health.

`fault-test` stops only the lab backend and attempts to restart it in a `finally`
block even when a check fails. Process termination/Docker failure can interrupt
cleanup; inspect state and run `python3 lab.py up` when needed. The test does not
cover slow upstreams, connection exhaustion, packet loss or large-scale recovery.

## Applying the operational pattern outside the lab

This repository does not automate a production cutover. A reviewed blue-green
maintenance plan should capture owners/window, current version/config/modules,
candidate compatibility, a staged test address, validation criteria and rollback.
For shared-address VM cutovers, confirm the former instance is stopped before
activating the replacement to avoid duplicate IP ownership. Do not force-stop
an unresponsive production VM as an automatic fallback.

Keep the prior instance intact during a time-bounded rollback window, while
documenting any security risk it retains. Verify service/auth/protocol behavior
and worker turnover after cutover, not only `nginx -t`. Production DNS, NAT,
firewall, upstream TLS and application contracts require their own evidence.
