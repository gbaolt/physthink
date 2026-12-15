#!/usr/bin/env python3
"""Drive PhysThink production build along real user paths and measure data-loading performance."""

from __future__ import annotations

import argparse
import json
import os
import secrets
import statistics
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

from playwright.sync_api import Browser, Page, sync_playwright

from common import (
    DEFAULT_PORT,
    REPO_ROOT,
    STATE_DIR,
    Fixtures,
    create_temp_session,
    delete_temp_sessions,
    discover_fixtures,
    is_port_free,
    load_env,
    log_path,
    make_signed_session_cookie,
    stop_process,
    wait_for_port_free,
    write_port_state,
)

WIRE_CATEGORIES = ("document", "script", "image", "font", "api", "other")
DIRECT_WIRE_CATEGORIES = frozenset({"document", "script", "image", "font"})

FEATURE_MAP: dict[str, tuple[str, ...]] = {
    "data-loading": (
        "courses",
        "course_preview",
        "dashboard",
        "course_overview",
        "lesson",
        "workspaces",
        "admin_courses",
        "admin_edit",
        "admin_lesson",
    ),
    "courses": ("courses", "course_preview"),
    "dashboard": ("dashboard", "course_overview", "lesson"),
    "workspace": ("workspaces",),
    "workspace-editor": ("workspace_editor",),
    "admin-courses": ("admin_courses", "admin_edit", "admin_lesson"),
}


@dataclass(frozen=True)
class RouteSpec:
    name: str
    path: str
    ready_expr: str


@dataclass(frozen=True)
class RouteResult:
    name: str
    data_ms: float
    ttfb_ms: float
    stream_ms: float
    wire_bytes: int
    wire_by_cat: dict[str, int]
    failed_requests: int


@dataclass(frozen=True)
class RunSample:
    cold: dict[str, RouteResult]
    warm: dict[str, RouteResult]


def build_feature_routes(feature: str, fx: Fixtures) -> list[RouteSpec]:
    slug = fx.course_slug or ""
    course_id = fx.course_id or ""
    lesson_id = fx.lesson_id or ""
    workspace_id = fx.workspace_id or ""

    specs: dict[str, RouteSpec] = {
        "courses": RouteSpec(
            name="courses",
            path="/courses",
            ready_expr=(
                "(document.querySelector('h1')?.textContent || '').includes('Explore Courses') && "
                "document.querySelectorAll('[data-slot=\"card-title\"]').length > 0"
            ),
        ),
        "course_preview": RouteSpec(
            name="course_preview",
            path=f"/courses/{slug}",
            ready_expr=(
                "(document.querySelector('h1')?.textContent?.trim() || '').length > 0 && "
                "(document.body.innerText || '').includes('Course Content')"
            ),
        ),
        "dashboard": RouteSpec(
            name="dashboard",
            path="/dashboard",
            ready_expr=(
                "(document.body.innerText || '').includes('WELCOME BACK!') && "
                "document.querySelectorAll('a[href^=\"/dashboard/course/\"]').length > 0"
            ),
        ),
        "course_overview": RouteSpec(
            name="course_overview",
            path=f"/dashboard/course/{slug}",
            ready_expr=(
                "(document.querySelector('h1')?.textContent?.trim() || '').length > 0 && "
                f"document.querySelectorAll('a[href^=\"/dashboard/course/{slug}/\"]').length > 0"
            ),
        ),
        "lesson": RouteSpec(
            name="lesson",
            path=f"/dashboard/course/{slug}/{lesson_id}",
            ready_expr=(
                "(document.querySelector('h1')?.textContent?.trim() || '').length > 0 && "
                "(document.body.innerText || '').includes('Chapter:')"
            ),
        ),
        "workspaces": RouteSpec(
            name="workspaces",
            path="/dashboard/workspace",
            ready_expr=(
                "(document.body.innerText || '').includes('Workspaces') && "
                "document.querySelectorAll('a[href^=\"/dashboard/workspace/\"]').length > 0"
            ),
        ),
        "workspace_editor": RouteSpec(
            name="workspace_editor",
            path=f"/dashboard/workspace/{workspace_id}",
            ready_expr=(
                "!(document.body.innerText || '').includes('Workspace not found') && "
                "!(document.body.innerText || '').includes('Loading chat...') && "
                "Boolean(document.querySelector('header input, input[placeholder*=\"Untitled\"], input')?.value?.trim())"
            ),
        ),
        "admin_courses": RouteSpec(
            name="admin_courses",
            path="/admin/courses",
            ready_expr=(
                "document.querySelectorAll('a[href*=\"/admin/courses/\"][href$=\"/edit\"]').length > 0"
            ),
        ),
        "admin_edit": RouteSpec(
            name="admin_edit",
            path=f"/admin/courses/{course_id}/edit",
            ready_expr="(document.body.innerText || '').includes('Edit Course:')",
        ),
        "admin_lesson": RouteSpec(
            name="admin_lesson",
            path=f"/admin/courses/{course_id}/lesson/{lesson_id}",
            ready_expr="(document.body.innerText || '').includes('Lesson Configuration')",
        ),
    }

    return [specs[name] for name in FEATURE_MAP[feature]]


def classify_resource(url: str, resource_type: str) -> str:
    rt = (resource_type or "").lower()
    if rt in DIRECT_WIRE_CATEGORIES:
        return rt
    if rt in ("fetch", "xhr") or "/rpc/" in url or "/api/" in url or "_rsc=" in url:
        return "api"
    return "other"


def stop_server(proc: subprocess.Popen[str], port: int) -> bool:
    stopped = stop_process(proc)
    if stopped:
        write_port_state(port, pid=None)
    port_freed = wait_for_port_free(port, timeout=5.0)
    return stopped and port_freed


def start_server(port: int, log_handle: Any) -> subprocess.Popen[str]:
    if not wait_for_port_free(port, timeout=5.0):
        raise RuntimeError(f"port {port} did not become free before server start")

    env = os.environ.copy()
    env["BETTER_AUTH_URL"] = f"http://localhost:{port}"
    env["NEXT_PUBLIC_APP_URL"] = f"http://localhost:{port}"
    env["ARCJET_ENV"] = "development"

    popen_kwargs: dict[str, Any] = {
        "cwd": str(REPO_ROOT),
        "stdout": log_handle,
        "stderr": subprocess.STDOUT,
        "text": True,
        "env": env,
    }
    if os.name != "nt":
        popen_kwargs["start_new_session"] = True

    proc = subprocess.Popen(["bunx", "next", "start", "-p", str(port)], **popen_kwargs)

    try:
        write_port_state(port, pid=proc.pid)
        deadline = time.time() + 30.0
        base = f"http://localhost:{port}"
        while time.time() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"next start exited early with code {proc.returncode}")
            try:
                with urllib.request.urlopen(f"{base}/", timeout=2) as resp:
                    if resp.status == 200:
                        return proc
            except Exception:
                time.sleep(0.2)
        raise RuntimeError(f"next start did not become ready on port {port} within 30s")
    except BaseException:
        stop_server(proc, port)
        raise


def measure_route(
    page: Page,
    cdp: Any,
    base: str,
    route: RouteSpec,
    screenshot_path: Path | None,
) -> RouteResult:
    req_types: dict[str, tuple[str, str]] = {}
    wire_by_cat = {cat: 0 for cat in WIRE_CATEGORIES}
    failed_requests = 0

    def on_request(params: dict[str, Any]) -> None:
        req_id = params.get("requestId", "")
        url = params.get("request", {}).get("url", "")
        req_types[req_id] = (url, params.get("type", "Other"))

    def on_response(params: dict[str, Any]) -> None:
        nonlocal failed_requests
        resp_info = params.get("response", {})
        url = resp_info.get("url", "")
        status = int(resp_info.get("status") or 0)
        if url.startswith(base) and status >= 400:
            failed_requests += 1

    def on_finished(params: dict[str, Any]) -> None:
        req_id = params.get("requestId", "")
        encoded = int(params.get("encodedDataLength") or 0)
        url, rtype = req_types.get(req_id, ("", "Other"))
        wire_by_cat[classify_resource(url, rtype)] += max(encoded, 0)

    def on_failed(params: dict[str, Any]) -> None:
        nonlocal failed_requests
        req_id = params.get("requestId", "")
        url, _ = req_types.get(req_id, ("", ""))
        if url.startswith(base) and not params.get("canceled"):
            failed_requests += 1

    ready_fn = (
        f"() => document.querySelectorAll('[data-slot=\"skeleton\"]').length === 0 && ({route.ready_expr})"
    )

    cdp.on("Network.requestWillBeSent", on_request)
    cdp.on("Network.responseReceived", on_response)
    cdp.on("Network.loadingFinished", on_finished)
    cdp.on("Network.loadingFailed", on_failed)
    try:
        t0 = time.perf_counter()
        resp = page.goto(f"{base}{route.path}", wait_until="domcontentloaded", timeout=20000)
        status = resp.status if resp else 0
        if status != 200:
            raise RuntimeError(f"{route.path} returned HTTP {status} (final URL: {page.url})")
        if "/login" in page.url:
            raise RuntimeError(f"{route.path} redirected to login: {page.url}")

        page.wait_for_function(ready_fn, timeout=20000)
        data_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    finally:
        cdp.remove_listener("Network.requestWillBeSent", on_request)
        cdp.remove_listener("Network.responseReceived", on_response)
        cdp.remove_listener("Network.loadingFinished", on_finished)
        cdp.remove_listener("Network.loadingFailed", on_failed)

    nav_info = page.evaluate(
        """() => {
            const nav = performance.getEntriesByType('navigation')[0];
            if (!nav) return { ttfb_ms: 0, stream_ms: 0 };
            return {
                ttfb_ms: Math.round((nav.responseStart - nav.requestStart) * 10) / 10,
                stream_ms: Math.round((nav.responseEnd - nav.responseStart) * 10) / 10,
            };
        }"""
    )

    if screenshot_path is not None:
        try:
            page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(screenshot_path), full_page=False)

    return RouteResult(
        name=route.name,
        data_ms=data_ms,
        ttfb_ms=float(nav_info["ttfb_ms"]),
        stream_ms=float(nav_info["stream_ms"]),
        wire_bytes=sum(wire_by_cat.values()),
        wire_by_cat=wire_by_cat,
        failed_requests=failed_requests,
    )


def run_pass(
    page: Page,
    cdp: Any,
    base: str,
    routes: list[RouteSpec],
    screenshots_dir: Path | None,
    evidence: list[str],
) -> dict[str, RouteResult]:
    results: dict[str, RouteResult] = {}
    for route in routes:
        shot_path = screenshots_dir / f"{route.name}.png" if screenshots_dir else None
        results[route.name] = measure_route(page, cdp, base, route, shot_path)
        if shot_path and shot_path.exists():
            evidence.append(str(shot_path))
    return results


def execute_run(
    browser: Browser,
    port: int,
    signed_cookie: str,
    routes: list[RouteSpec],
    screenshots_dir: Path | None,
    evidence: list[str],
    log_handle: Any,
) -> RunSample:
    base = f"http://localhost:{port}"
    proc = start_server(port, log_handle)
    sample: RunSample | None = None
    run_error: BaseException | None = None
    try:
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        try:
            context.add_cookies(
                [
                    {
                        "name": "better-auth.session_token",
                        "value": signed_cookie,
                        "url": base,
                        "httpOnly": True,
                        "sameSite": "Lax",
                    }
                ]
            )
            page = context.new_page()
            cdp = context.new_cdp_session(page)
            cdp.send("Network.enable")

            # Populate Better Auth cookieCache and warm shared layout static chunks.
            page.goto(f"{base}/api/auth/get-session", wait_until="load", timeout=15000)
            page.goto(f"{base}/", wait_until="load", timeout=15000)

            cold = run_pass(page, cdp, base, routes, screenshots_dir, evidence)
            warm = run_pass(page, cdp, base, routes, None, evidence)
            sample = RunSample(cold=cold, warm=warm)
        finally:
            context.close()
    except BaseException as exc:
        run_error = exc
        raise
    finally:
        stopped_ok = stop_server(proc, port)
        if not stopped_ok and run_error is None:
            raise RuntimeError(f"failed to stop next start (pid={proc.pid}) on port {port}")
    assert sample is not None
    return sample


def _median(vals: list[float]) -> float:
    return round(float(statistics.median(vals)), 1) if vals else 0.0


def _spread(vals: list[float]) -> float:
    return round(float(max(vals) - min(vals)), 1) if len(vals) >= 2 else 0.0


def summarize_runs(routes: list[RouteSpec], samples: list[RunSample]) -> tuple[dict[str, Any], int]:
    cold_totals = [round(sum(r.data_ms for r in s.cold.values()), 1) for s in samples]
    warm_totals = [round(sum(r.data_ms for r in s.warm.values()), 1) for s in samples]
    run_totals = [round(c + w, 1) for c, w in zip(cold_totals, warm_totals)]
    wire_totals = [sum(r.wire_bytes for r in s.cold.values()) for s in samples]

    failed_subrequests = sum(
        r.failed_requests
        for s in samples
        for r in (*s.cold.values(), *s.warm.values())
    )

    median_total = _median(run_totals)
    spread_total = _spread(run_totals)
    spread_pct = round((spread_total / median_total) * 100.0, 2) if median_total > 0 else 0.0

    wire_by_cat = {
        cat: int(statistics.median([sum(r.wire_by_cat[cat] for r in s.cold.values()) for s in samples]))
        if samples
        else 0
        for cat in WIRE_CATEGORIES
    }

    route_breakdown = {}
    for route in routes:
        c_ms = _median([s.cold[route.name].data_ms for s in samples])
        w_ms = _median([s.warm[route.name].data_ms for s in samples])
        route_breakdown[route.name] = {
            "cold_ms": c_ms,
            "warm_ms": w_ms,
            "cold_ttfb_ms": _median([s.cold[route.name].ttfb_ms for s in samples]),
            "warm_ttfb_ms": _median([s.warm[route.name].ttfb_ms for s in samples]),
            "cold_stream_ms": _median([s.cold[route.name].stream_ms for s in samples]),
            "warm_stream_ms": _median([s.warm[route.name].stream_ms for s in samples]),
            "total_ms": round(c_ms + w_ms, 1),
        }

    metrics = {
        "primary": "data_load_ms",
        "unit": "ms",
        "median": median_total,
        "spread": spread_total,
        "spread_pct": spread_pct,
        "runs_ms": run_totals,
        "breakdown": {
            "cold_total_ms": _median(cold_totals),
            "warm_total_ms": _median(warm_totals),
            "wire_bytes_median": int(statistics.median(wire_totals)) if wire_totals else 0,
            "wire_bytes_by_category": wire_by_cat,
            "routes": route_breakdown,
        },
    }
    return metrics, failed_subrequests


def emit_error(feature: str, runs: int, error: str) -> int:
    print(
        json.dumps(
            {
                "ok": False,
                "feature": feature,
                "runs": runs,
                "failed": 1,
                "unsettled": 1,
                "flags": ["ARCJET_ENV=development (localhost missing client IP)"],
                "metrics": {
                    "primary": "data_load_ms",
                    "unit": "ms",
                    "median": 0.0,
                    "spread": 0.0,
                    "spread_pct": 0.0,
                    "runs_ms": [],
                    "breakdown": {},
                },
                "evidence": [],
                "error": error,
            }
        )
    )
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Drive PhysThink feature verification")
    parser.add_argument("--feature", required=True)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--screenshots", type=str, default=None)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()

    if args.feature not in FEATURE_MAP:
        return emit_error(
            args.feature,
            args.runs,
            f"Unknown feature: {args.feature}. Valid: {', '.join(FEATURE_MAP)}",
        )
    if args.runs < 1:
        return emit_error(args.feature, args.runs, "--runs must be >= 1")
    if not is_port_free(args.port):
        return emit_error(args.feature, args.runs, f"port {args.port} is already in use")

    env = load_env()
    secret = env.get("BETTER_AUTH_SECRET", "")
    if not secret:
        return emit_error(args.feature, args.runs, "BETTER_AUTH_SECRET missing in environment")

    try:
        fixtures = discover_fixtures()
    except Exception as exc:
        return emit_error(args.feature, args.runs, f"fixture discovery failed: {exc}")

    missing = fixtures.missing_fields(require_enrollment=args.feature in ("data-loading", "dashboard"))
    if missing:
        return emit_error(args.feature, args.runs, f"missing DB fixtures: {', '.join(missing)}")

    routes = build_feature_routes(args.feature, fixtures)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    srv_log = log_path(args.port)
    screenshots_dir = Path(args.screenshots).resolve() if args.screenshots else None
    evidence: list[str] = []

    session_id = f"verify_sess_{os.getpid()}_{secrets.token_hex(6)}"
    session_token = f"verify_tok_{secrets.token_urlsafe(24)}"
    write_port_state(args.port, session_id=session_id)
    try:
        create_temp_session(session_id, session_token, fixtures.user_id or "")
    except Exception as exc:
        write_port_state(args.port, session_id=None)
        return emit_error(args.feature, args.runs, f"create temp session failed: {exc}")

    signed_cookie = make_signed_session_cookie(session_token, secret)
    samples: list[RunSample] = []
    failed = 0
    unsettled = 0
    error_msg: str | None = None

    try:
        with open(srv_log, "w", encoding="utf-8") as log_handle:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                try:
                    for run_idx in range(args.runs):
                        shot_dir = screenshots_dir if run_idx == args.runs - 1 else None
                        samples.append(
                            execute_run(
                                browser=browser,
                                port=args.port,
                                signed_cookie=signed_cookie,
                                routes=routes,
                                screenshots_dir=shot_dir,
                                evidence=evidence,
                                log_handle=log_handle,
                            )
                        )
                finally:
                    browser.close()
    except Exception as exc:
        failed += 1
        unsettled += 1
        tail = ""
        try:
            tail = "\n".join(srv_log.read_text(encoding="utf-8").splitlines()[-20:])
        except Exception:
            pass
        error_msg = f"{exc} | server_log={srv_log} | tail={tail[:400]}"
    finally:
        try:
            delete_temp_sessions([session_id])
            write_port_state(args.port, session_id=None)
        except Exception:
            # Leave session_id in port state so cleanup.py can retry deletion.
            pass

    metrics, failed_subrequests = summarize_runs(routes, samples)
    failed += failed_subrequests
    ok = failed == 0 and unsettled == 0 and error_msg is None and len(samples) == args.runs

    print(
        json.dumps(
            {
                "ok": ok,
                "feature": args.feature,
                "runs": args.runs,
                "failed": failed,
                "unsettled": unsettled,
                "flags": ["ARCJET_ENV=development (localhost missing client IP)"],
                "metrics": metrics,
                "evidence": evidence,
                "error": error_msg,
            }
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
