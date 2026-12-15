#!/usr/bin/env python3
"""Read-only environment, build, DB, and port readiness check for PhysThink."""

from __future__ import annotations

import argparse
import json
import shutil
import sys

sys.dont_write_bytecode = True

from common import (
    DEFAULT_PORT,
    REPO_ROOT,
    discover_fixtures,
    is_port_free,
    load_env,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify PhysThink readiness")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()

    checks: dict[str, bool] = {}
    errors: list[str] = []

    checks["bun"] = shutil.which("bun") is not None
    if not checks["bun"]:
        errors.append("bun not found on PATH")

    try:
        import playwright  # noqa: F401

        checks["playwright"] = True
    except Exception as exc:
        checks["playwright"] = False
        errors.append(f"playwright unavailable: {exc}")

    build_id = REPO_ROOT / ".next" / "BUILD_ID"
    checks["next_build"] = build_id.exists()
    if not checks["next_build"]:
        errors.append(".next/BUILD_ID missing; run `bun run build` first")

    env = load_env()
    required_env = ["DATABASE_URL", "BETTER_AUTH_SECRET"]
    missing_env = [k for k in required_env if not env.get(k)]
    checks["env"] = len(missing_env) == 0
    if missing_env:
        errors.append(f"missing .env keys: {', '.join(missing_env)}")

    checks["port_free"] = is_port_free(args.port)
    if not checks["port_free"]:
        errors.append(f"port {args.port} is already in use")

    fixtures = None
    if checks["bun"] and checks["env"]:
        try:
            fixtures = discover_fixtures()
            missing_fixtures = [
                k
                for k in ("userId", "courseId", "courseSlug", "lessonId", "workspaceId")
                if not fixtures.get(k)
            ]
            checks["db_fixtures"] = len(missing_fixtures) == 0
            if missing_fixtures:
                errors.append(f"missing DB fixtures: {', '.join(missing_fixtures)}")
        except Exception as exc:
            checks["db_fixtures"] = False
            errors.append(f"db check failed: {exc}")
    else:
        checks["db_fixtures"] = False

    ok = all(checks.values())
    out = {
        "ok": ok,
        "port": args.port,
        "checks": checks,
        "fixtures_ready": bool(fixtures and checks["db_fixtures"]),
        "error": "; ".join(errors) if errors else None,
    }
    print(json.dumps(out))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
