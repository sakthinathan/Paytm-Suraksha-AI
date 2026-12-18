"""Deployment smoke-test script for staging/production health, readiness, and auth boundaries."""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class SmokeCheckResult:
    name: str
    path: str
    expected_status: int
    actual_status: int
    passed: bool


def _http_request(url: str, *, headers: dict[str, str] | None = None, timeout: float = 10.0) -> tuple[int, str]:
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", errors="replace")


def run_smoke_tests(
    base_url: str,
    *,
    token: str | None = None,
    requester=None,
) -> list[SmokeCheckResult]:
    """Run essential unauthenticated and optional authenticated smoke checks against base_url."""
    requester = requester or _http_request
    base = base_url.rstrip("/")
    checks: list[tuple[str, str, int, dict[str, str] | None]] = [
        ("liveness", "/health/live", 200, None),
        ("readiness", "/health/ready", 200, None),
        ("health_compat", "/health", 200, None),
        ("auth_me_required", "/api/v1/auth/me", 401, None),
        ("merchant_auth_required", "/api/v1/merchants/me", 401, None),
        ("consumer_auth_required", "/api/v1/consumer/me", 401, None),
        ("admin_auth_required", "/api/v1/admin/overview", 401, None),
        ("ai_status_auth_required", "/api/v1/ai/status", 401, None),
        ("catalogue_auth_required", "/api/v1/insurance/products", 401, None),
    ]
    if token:
        auth = {"Authorization": f"Bearer {token}"}
        checks.extend(
            [
                ("auth_me_authenticated", "/api/v1/auth/me", 200, auth),
                ("ai_status_authenticated", "/api/v1/ai/status", 200, auth),
                ("consents_authenticated", "/api/v1/consents/me", 200, auth),
                ("catalogue_authenticated", "/api/v1/insurance/products", 200, auth),
            ]
        )

    results: list[SmokeCheckResult] = []
    for name, path, expected, headers in checks:
        status_code, _body = requester(f"{base}{path}", headers=headers)
        results.append(
            SmokeCheckResult(
                name=name,
                path=path,
                expected_status=expected,
                actual_status=status_code,
                passed=(status_code == expected),
            )
        )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run deployment smoke tests without printing secrets")
    parser.add_argument("--base-url", required=True, help="Base URL of deployed backend API")
    parser.add_argument("--token", default=None, help="Optional bearer JWT for authenticated checks")
    args = parser.parse_args(argv)

    results = run_smoke_tests(args.base_url, token=args.token)
    payload = [
        {
            "name": r.name,
            "path": r.path,
            "expected_status": r.expected_status,
            "actual_status": r.actual_status,
            "passed": r.passed,
        }
        for r in results
    ]
    print(json.dumps({"results": payload, "all_passed": all(r.passed for r in results)}))
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
