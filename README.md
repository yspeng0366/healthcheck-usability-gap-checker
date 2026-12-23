# healthcheck-usability-gap-checker

A health endpoint returning `200` only proves the process is up. It does not
prove the service can do work: auth may be unconfigured, no account or model
backend may be attached, and the first real call may still fail. Reporting
"healthz 200" as "ready to dispatch" is how an empty workbench gets treated
as a usable service.

This shell is an **offline, pure-function judge** for that gap. You collect
the evidence yourself; it makes no network requests and stores no secrets.

## Verdicts

| Verdict | Meaning |
|---|---|
| `usable` | healthz 2xx + auth/account/backend configured + one real probe call ok |
| `empty_workbench` | healthz up, but a required component is missing, or the real probe failed |
| `unconfigured` | healthz up, nothing configured at all |
| `probe_unverified` | evidence incomplete (no valid healthz, unknown config, or no successful real probe yet) |
| `down` | healthz returned a non-2xx status |

Precedence: `down` > `unconfigured` > `empty_workbench` >
`probe_unverified` > `usable`. Switch states (e.g. registration open,
auto-update on) are compared against `expected_switches` and reported as
warnings only; they never change the verdict.

## Usage

```python
from healthcheck_usability import assess_usability

result = assess_usability({
    "healthz_status": 200,          # example value
    "auth_configured": True,
    "account_configured": False,    # <- the gap: up, but no account
    "model_configured": True,
    "configured_items": ["auth", "backend"],
    "probe_result": "not_run",      # ok | fail | not_run | unknown
    "registration_open": False,
    "auto_update_enabled": False,
    "expected_switches": {"registration_open": False, "auto_update_enabled": False},
})
# result["verdict"] == "empty_workbench", result["usable"] is False
# result["reasons"] / ["warnings"] / ["gaps"] explain the call.
```

All evidence keys are optional; missing means unknown, and unknown never
counts as configured. Malformed values (a bool posing as a status code, a
non-string probe result, a string where a list belongs) are reported as
warnings/gaps instead of crashing or silently passing. `probe_detail` is
accepted for caller bookkeeping and is never echoed into the result.

## How this differs from neighbouring tools

- **Uptime / healthcheck checkers** poll an endpoint and report up/down.
  This tool never polls; it judges evidence you already collected.
- **Liveness/readiness probe libraries** implement the endpoint side. This
  tool is the consumer side: deciding whether "up" may be read as "usable".
- **`model-lane-health-probe`** (sibling shell) probes model lanes
  themselves. This checker is service-level: it combines healthz, configured
  auth/account/backend, one real probe outcome and switch states into a
  single dispatchability verdict.

## Layout

- `src/healthcheck_usability.py` — the pure-function judge (interface shell)
- `tests/test_healthcheck_usability.py` — unittest suite
- `config.example.yaml` — example evidence shape (all values are examples)

Run tests with `python3 -m unittest discover -s tests -v`.

MIT licensed. This is a shell: structure, interface and judging rules only —
no deployment-specific configuration, endpoints or credentials.
