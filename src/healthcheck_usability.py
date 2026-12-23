"""Offline verdict for the gap between "healthz says 200" and "usable".

Pure functions only: no network requests, no credential handling, no I/O.
Callers collect evidence themselves (health endpoint status, whether auth /
account / backend are configured, one real probe call result, switch states)
and pass it in as a plain dict. This module only judges that evidence, so a
service whose health endpoint returns 200 but which has no account, model or
auth configured -- an empty workbench -- is never reported as dispatchable.
"""
from __future__ import annotations

from typing import Any

VERDICTS = ("usable", "empty_workbench", "unconfigured", "probe_unverified", "down")
_CONFIG_FLAGS = ("auth_configured", "account_configured", "model_configured")
_PROBE_RESULTS = ("ok", "fail", "not_run", "unknown")
_KNOWN_KEYS = frozenset(
    {
        "healthz_status",
        "configured_items",
        "probe_result",
        "probe_detail",
        "registration_open",
        "auto_update_enabled",
        "expected_switches",
    }
    | set(_CONFIG_FLAGS)
)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def assess_usability(evidence: dict) -> dict:
    """Judge collected evidence; never mutates ``evidence``.

    Evidence keys (all optional, missing means unknown):
      healthz_status: int HTTP status of the health endpoint.
      auth_configured / account_configured / model_configured: bool.
      configured_items: list[str] names of configured components.
      probe_result: "ok" | "fail" | "not_run" | "unknown" -- result of one
        real call through the service, not the health endpoint.
      probe_detail: str free-text note about the probe (never echoed back).
      registration_open / auto_update_enabled: bool switch states.
      expected_switches: dict[str, bool] expected switch states.

    Returns {"verdict", "usable", "reasons", "warnings", "gaps"} where
    verdict is one of VERDICTS. Precedence: down (healthz non-2xx) >
    unconfigured (nothing configured) > empty_workbench (something required
    missing, or probe failed) > probe_unverified (evidence incomplete) >
    usable (healthz 2xx + fully configured + probe ok). Switch mismatches
    are warnings only; they never change the verdict.
    """
    if not isinstance(evidence, dict):
        raise TypeError("evidence must be a dict")

    reasons: list[str] = []
    warnings: list[str] = []
    gaps: list[str] = []

    for key in evidence:
        if not isinstance(key, str) or key not in _KNOWN_KEYS:
            warnings.append(f"unknown evidence key ignored: {key!r}")

    # --- switches (warnings only, collected for every verdict) ---
    expected = evidence.get("expected_switches")
    if expected is not None:
        if not isinstance(expected, dict):
            warnings.append("expected_switches malformed, ignored")
        else:
            for name, want in expected.items():
                if not isinstance(name, str) or not isinstance(want, bool):
                    warnings.append(f"expected_switches entry malformed: {name!r}")
                    continue
                actual = evidence.get(name)
                if not isinstance(actual, bool):
                    warnings.append(f"switch {name} state unknown, expected {want}")
                    gaps.append(f"switch:{name}")
                elif actual != want:
                    warnings.append(f"switch {name} is {actual}, expected {want}")

    detail = evidence.get("probe_detail")
    if detail is not None and not isinstance(detail, str):
        warnings.append("probe_detail malformed, ignored")

    # --- healthz ---
    healthz = evidence.get("healthz_status")
    healthz_ok = False
    healthz_down = False
    if not _is_int(healthz) or not 100 <= healthz <= 599:
        gaps.append("healthz_status")
        reasons.append("healthz status missing or invalid")
    elif 200 <= healthz < 300:
        healthz_ok = True
    else:
        healthz_down = True
        reasons.append(f"healthz returned non-2xx status {healthz}")

    # --- configuration ---
    flags: dict[str, bool | None] = {}
    for name in _CONFIG_FLAGS:
        value = evidence.get(name)
        if isinstance(value, bool):
            flags[name] = value
        else:
            flags[name] = None
            gaps.append(name)
            if value is not None:
                warnings.append(f"{name} malformed (not bool), treated as unknown")

    items = evidence.get("configured_items")
    items_state = "unknown"  # unknown | empty | present
    if items is None:
        gaps.append("configured_items")
    elif not isinstance(items, (list, tuple)) or not all(
        isinstance(i, str) and i.strip() for i in items
    ):
        warnings.append("configured_items malformed, treated as unknown")
        gaps.append("configured_items")
    elif len(items) == 0:
        items_state = "empty"
    else:
        items_state = "present"

    known = [v for v in flags.values() if v is not None]
    any_false = any(v is False for v in known)
    all_false = len(known) == len(_CONFIG_FLAGS) and not any(known)
    # configured_items is corroborating evidence: its absence only blocks a
    # usable verdict when the three flags do not already prove configuration.
    config_unknown = len(known) < len(_CONFIG_FLAGS) or (
        items_state == "unknown" and not all(known)
    )
    nothing_configured = all_false or (
        not any(known) and items_state == "empty"
    ) or (not known and items_state == "unknown" and healthz_ok)

    # --- probe ---
    probe = evidence.get("probe_result")
    if isinstance(probe, str):
        probe = probe.strip().lower()
    if probe not in _PROBE_RESULTS:
        if probe is not None:
            warnings.append("probe_result malformed, treated as unknown")
        probe = "unknown"
        gaps.append("probe_result")

    # --- verdict by precedence ---
    if healthz_down:
        verdict = "down"
    elif nothing_configured:
        verdict = "unconfigured"
        reasons.append("healthz may be up, but nothing is configured")
    elif any_false or items_state == "empty":
        verdict = "empty_workbench"
        missing = [n for n, v in flags.items() if v is False]
        if items_state == "empty":
            missing.append("configured_items")
        reasons.append("required component(s) not configured: " + ", ".join(missing))
    elif probe == "fail":
        verdict = "empty_workbench"
        reasons.append("configured, but the real probe call failed")
    elif not healthz_ok:
        verdict = "probe_unverified"
        reasons.append("cannot confirm usability without a valid healthz status")
    elif config_unknown:
        verdict = "probe_unverified"
        reasons.append("configuration evidence incomplete")
    elif probe != "ok":
        verdict = "probe_unverified"
        reasons.append(f"no successful real probe yet (probe_result={probe})")
    else:
        verdict = "usable"
        reasons.append("healthz 2xx, fully configured, real probe ok")

    return {
        "verdict": verdict,
        "usable": verdict == "usable",
        "reasons": reasons,
        "warnings": warnings,
        "gaps": gaps,
    }
