#!/usr/bin/env python3
"""Drive PhysThink production build along real user paths and measure data-loading performance."""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

from playwright.sync_api import Page, sync_playwright

from common import (
    DEFAULT_PORT,
    LOG_FILE,
    REPO_ROOT,
    STATE_DIR,
    create_temp_session,
    discover_fixtures,
    is_port_free,
    load_env,
    make_signed_session_cookie,
    register_pid,
    register_session_id,
    stop_pid,
    unregister_pid,
)

def build_feature_routes(feature: str, fx: dict[str, Any]) -> list[dict[str, Any]]:
    slug = fx["courseSlug"]
    course_id = fx["courseId"]
    lesson_id = fx["lessonId"]
    workspace_id = fx["workspaceId"]

    all_routes = {
        "courses": {
            "name": "courses",
            "path": "/courses",
            "assert_js": """() => {
                const h1 = document.querySelector('h1')?.textContent || '';
                const cards = document.querySelectorAll('[data-slot="card-title"]').length;
                const skels = document.querySelectorAll('[data-slot="skeleton"]').length;
                return h1.includes('Explore Courses') && cards > 0 && skels === 0;
            }""",
        },
        "course_preview": {
            "name": "course_preview",
            "path": f"/courses/{slug}",
            "assert_js": """() => {
                const text = document.body.innerText || '';
                const h1 = document.querySelector('h1')?.textContent?.trim() || '';
                const skels = document.querySelectorAll('[data-slot="skeleton"]').length;
                return h1.length > 0 && text.includes('Course Content') && skels === 0;
            }""",
        },
        "dashboard": {
            "name": "dashboard",
            "path": "/dashboard",
            "assert_js": """() => {
                const text = document.body.innerText || '';
                const enrolled = document.querySelectorAll('a[href^="/dashboard/course/"]').length;
                const skels = document.querySelectorAll('[data-slot="skeleton"]').length;
                return text.includes('WELCOME BACK!') && enrolled > 0 && skels === 0;
            }""",
        },
        "course_overview": {
            "name": "course_overview",
            "path": f"/dashboard/course/{slug}",
            "assert_js": f"""() => {{
                const h1 = document.querySelector('h1')?.textContent?.trim() || '';
                const lessonLinks = document.querySelectorAll('a[href^="/dashboard/course/{slug}/"]').length;
                const skels = document.querySelectorAll('[data-slot="skeleton"]').length;
                return h1.length > 0 && lessonLinks > 0 && skels === 0;
            }}""",
        },
        "lesson": {
            "name": "lesson",
            "path": f"/dashboard/course/{slug}/{lesson_id}",
            "assert_js": """() => {
                const text = document.body.innerText || '';
                const h1 = document.querySelector('h1')?.textContent?.trim() || '';
                const skels = document.querySelectorAll('[data-slot="skeleton"]').length;
                return h1.length > 0 && text.includes('Chapter:') && skels === 0;
            }""",
        },
        "workspaces": {
            "name": "workspaces",
            "path": "/dashboard/workspace",
            "assert_js": """() => {
                const text = document.body.innerText || '';
                const wsLinks = document.querySelectorAll('a[href^="/dashboard/workspace/"]').length;
                const skels = document.querySelectorAll('[data-slot="skeleton"]').length;
                return text.includes('Workspaces') && wsLinks > 0 && skels === 0;
            }""",
        },
        "workspace_editor": {
            "name": "workspace_editor",
            "path": f"/dashboard/workspace/{workspace_id}",
            "assert_js": """() => {
                const text = document.body.innerText || '';
                const skels = document.querySelectorAll('[data-slot="skeleton"]').length;
                const titleInput = document.querySelector('header input, input[placeholder*="Untitled"], input');
                const hasTitle = Boolean(titleInput && titleInput.value && titleInput.value.trim().length > 0);
                const chatLoaded = !text.includes('Loading chat...');
                const notFound = text.includes('Workspace not found');
                return !notFound && hasTitle && chatLoaded && skels === 0;
            }""",
        },
        "admin_courses": {
            "name": "admin_courses",
            "path": "/admin/courses",
            "assert_js": """() => {
                const editLinks = document.querySelectorAll('a[href*="/admin/courses/"][href$="/edit"]').length;
                const skels = document.querySelectorAll('[data-slot="skeleton"]').length;
                return editLinks > 0 && skels === 0;
            }""",
        },
        "admin_edit": {
            "name": "admin_edit",
            "path": f"/admin/courses/{course_id}/edit",
            "assert_js": """() => {
                const text = document.body.innerText || '';
                const skels = document.querySelectorAll('[data-slot="skeleton"]').length;
                return text.includes('Edit Course:') && skels === 0;
            }""",
        },
        "admin_lesson": {
            "name": "admin_lesson",
            "path": f"/admin/courses/{course_id}/lesson/{lesson_id}",
            "assert_js": """() => {
                const text = document.body.innerText || '';
                const skels = document.querySelectorAll('[data-slot="skeleton"]').length;
                return text.includes('Lesson Configuration') && skels === 0;
            }""",
        },
    }

    feature_map = {
        "data-loading": [
            "courses",
            "course_preview",
            "dashboard",
            "course_overview",
            "lesson",
            "workspaces",
            "admin_courses",
            "admin_edit",
            "admin_lesson",
        ],
        "courses": ["courses", "course_preview"],
        "dashboard": ["dashboard", "course_overview", "lesson"],
        "workspace": ["workspaces"],
        "workspace-editor": ["workspace_editor"],
        "admin-courses": ["admin_courses", "admin_edit", "admin_lesson"],
    }

    if feature not in feature_map:
        raise ValueError(f"Unknown feature: {feature}. Valid: {', '.join(feature_map)}")
    return [all_routes[k] for k in feature_map[feature]]


def classify_resource(url: str, resource_type: str) -> str:
    rt = (resource_type or "").lower()
    if rt == "document":
        return "document"
    if rt in ("script",):
        return "script"
    if rt in ("image",):
        return "image"
    if rt in ("font",):
        return "font"
    if rt in ("fetch", "xhr") or "/rpc/" in url or "/api/" in url or "_rsc=" in url:
        return "api"
    return "other"


def start_server(port: int, log_handle: Any) -> subprocess.Popen[str]:
    env = os.environ.copy()
    env["BETTER_AUTH_URL"] = f"http://localhost:{port}"
    env["NEXT_PUBLIC_APP_URL"] = f"http://localhost:{port}"
    env["ARCJET_ENV"] = "development"
    proc = subprocess.Popen(
        ["bunx", "next", "start", "-p", str(port)],
        cwd=str(REPO_ROOT),
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    )
    register_pid(proc.pid)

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


def stop_server(proc: subprocess.Popen[str]) -> None:
    pid = proc.pid
    stop_pid(pid)
    try:
        proc.wait(timeout=5)
    except Exception:
        pass
    unregister_pid(pid)


def measure_route(
    page: Page,
    cdp: Any,
    base: str,
    route: dict[str, Any],
    screenshot_path: Path | None,
) -> dict[str, Any]:
    req_types: dict[str, tuple[str, str]] = {}
    wire_by_cat = {"document": 0, "script": 0, "image": 0, "font": 0, "api": 0, "other": 0}
    failed_requests = 0

    def on_request(params: dict[str, Any]) -> None:
        req_id = params.get("requestId", "")
        url = params.get("request", {}).get("url", "")
        rtype = params.get("type", "Other")
        req_types[req_id] = (url, rtype)

    def on_finished(params: dict[str, Any]) -> None:
        req_id = params.get("requestId", "")
        encoded = int(params.get("encodedDataLength") or 0)
        url, rtype = req_types.get(req_id, ("", "Other"))
        cat = classify_resource(url, rtype)
        wire_by_cat[cat] += max(encoded, 0)

    def on_failed(params: dict[str, Any]) -> None:
        nonlocal failed_requests
        req_id = params.get("requestId", "")
        url, _ = req_types.get(req_id, ("", ""))
        if url.startswith(base) and not params.get("canceled"):
            failed_requests += 1

    cdp.on("Network.requestWillBeSent", on_request)
    cdp.on("Network.loadingFinished", on_finished)
    cdp.on("Network.loadingFailed", on_failed)

    t0 = time.perf_counter()
    resp = page.goto(f"{base}{route['path']}", wait_until="domcontentloaded", timeout=20000)
    status = resp.status if resp else 0
    if status != 200:
        raise RuntimeError(f"{route['path']} returned HTTP {status} (final URL: {page.url})")
    if "/login" in page.url:
        raise RuntimeError(f"{route['path']} redirected to login: {page.url}")

    page.wait_for_function(route["assert_js"], timeout=20000)
    data_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    if screenshot_path is not None:
        try:
            page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(screenshot_path), full_page=False)

    cdp.remove_listener("Network.requestWillBeSent", on_request)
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

    return {
        "name": route["name"],
        "data_ms": data_ms,
        "ttfb_ms": nav_info["ttfb_ms"],
        "stream_ms": nav_info["stream_ms"],
        "wire_bytes": sum(wire_by_cat.values()),
        "wire_by_cat": wire_by_cat,
        "failed_requests": failed_requests,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Drive PhysThink feature verification")
    parser.add_argument("--feature", required=True)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--screenshots", type=str, default=None)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()

    if args.runs < 1:
        print(json.dumps({"ok": False, "error": "--runs must be >= 1"}))
        return 1

    if not is_port_free(args.port):
        print(json.dumps({"ok": False, "error": f"port {args.port} is already in use"}))
        return 1

    env = load_env()
    secret = env.get("BETTER_AUTH_SECRET", "")
    if not secret:
        print(json.dumps({"ok": False, "error": "BETTER_AUTH_SECRET missing in .env"}))
        return 1

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    screenshots_dir = Path(args.screenshots).resolve() if args.screenshots else None
    evidence: list[str] = []

    fixtures = discover_fixtures()
    routes = build_feature_routes(args.feature, fixtures)

    session_id = f"verify_sess_{int(time.time() * 1000)}"
    session_token = f"verify_tok_{int(time.time() * 1000)}_{os.getpid()}"
    create_temp_session(session_id, session_token, fixtures["userId"])
    register_session_id(session_id)
    signed_cookie = make_signed_session_cookie(session_token, secret)

    run_totals_ms: list[float] = []
    run_cold_ms: list[float] = []
    run_warm_ms: list[float] = []
    run_wire_bytes: list[int] = []
    per_route_cold: dict[str, list[float]] = {r["name"]: [] for r in routes}
    per_route_warm: dict[str, list[float]] = {r["name"]: [] for r in routes}
    per_route_cold_stream: dict[str, list[float]] = {r["name"]: [] for r in routes}
    per_route_warm_stream: dict[str, list[float]] = {r["name"]: [] for r in routes}
    per_cat_bytes: dict[str, list[int]] = {
        c: [] for c in ("document", "script", "image", "font", "api", "other")
    }

    failed = 0
    unsettled = 0
    error_msg: str | None = None
    base = f"http://localhost:{args.port}"

    with open(LOG_FILE, "w", encoding="utf-8") as log_handle:
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                try:
                    for run_idx in range(args.runs):
                        proc = start_server(args.port, log_handle)
                        try:
                            context = browser.new_context(
                                viewport={"width": 1280, "height": 800},
                            )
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

                            # Populate Better Auth cookieCache (same state as an active signed-in user)
                            page.goto(f"{base}/api/auth/get-session", wait_until="load", timeout=15000)
                            # Warm shared layout static chunks/fonts on public home page
                            page.goto(f"{base}/", wait_until="load", timeout=15000)

                            cold_sum = 0.0
                            warm_sum = 0.0
                            wire_sum = 0
                            cat_sum = {c: 0 for c in per_cat_bytes}

                            # Pass 1: Cold server cache (fresh next start)
                            for route in routes:
                                shot_path = (
                                    screenshots_dir / f"{route['name']}.png"
                                    if (screenshots_dir and run_idx == args.runs - 1)
                                    else None
                                )
                                res = measure_route(page, cdp, base, route, shot_path)
                                if shot_path and shot_path.exists():
                                    evidence.append(str(shot_path))
                                cold_sum += res["data_ms"]
                                wire_sum += res["wire_bytes"]
                                for c, v in res["wire_by_cat"].items():
                                    cat_sum[c] += v
                                per_route_cold[route["name"]].append(res["data_ms"])
                                per_route_cold_stream[route["name"]].append(res["stream_ms"])
                                if res["failed_requests"] > 0:
                                    failed += res["failed_requests"]

                            # Pass 2: Warm server cache
                            for route in routes:
                                res = measure_route(page, cdp, base, route, None)
                                warm_sum += res["data_ms"]
                                per_route_warm[route["name"]].append(res["data_ms"])
                                per_route_warm_stream[route["name"]].append(res["stream_ms"])
                                if res["failed_requests"] > 0:
                                    failed += res["failed_requests"]

                            run_cold_ms.append(round(cold_sum, 1))
                            run_warm_ms.append(round(warm_sum, 1))
                            run_totals_ms.append(round(cold_sum + warm_sum, 1))
                            run_wire_bytes.append(wire_sum)
                            for c, v in cat_sum.items():
                                per_cat_bytes[c].append(v)

                            context.close()
                        finally:
                            stop_server(proc)
                finally:
                    browser.close()
        except Exception as exc:
            failed += 1
            unsettled += 1
            tail = ""
            try:
                lines = LOG_FILE.read_text(encoding="utf-8").splitlines()[-20:]
                tail = "\n".join(lines)
            except Exception:
                pass
            error_msg = f"{exc} | server_log={LOG_FILE} | tail={tail[:400]}"

    def med(vals: list[float]) -> float:
        return round(float(statistics.median(vals)), 1) if vals else 0.0

    def spread(vals: list[float]) -> float:
        return round(float(max(vals) - min(vals)), 1) if len(vals) >= 2 else 0.0

    median_total = med(run_totals_ms)
    spread_total = spread(run_totals_ms)
    spread_pct = round((spread_total / median_total) * 100.0, 2) if median_total > 0 else 0.0

    breakdown = {
        "cold_total_ms": med(run_cold_ms),
        "warm_total_ms": med(run_warm_ms),
        "wire_bytes_median": int(statistics.median(run_wire_bytes)) if run_wire_bytes else 0,
        "wire_bytes_by_category": {
            c: int(statistics.median(v)) if v else 0 for c, v in per_cat_bytes.items()
        },
        "routes": {
            r["name"]: {
                "cold_ms": med(per_route_cold[r["name"]]),
                "warm_ms": med(per_route_warm[r["name"]]),
                "cold_stream_ms": med(per_route_cold_stream[r["name"]]),
                "warm_stream_ms": med(per_route_warm_stream[r["name"]]),
                "total_ms": round(
                    med(per_route_cold[r["name"]]) + med(per_route_warm[r["name"]]), 1
                ),
            }
            for r in routes
        },
    }

    ok = failed == 0 and unsettled == 0 and error_msg is None and len(run_totals_ms) == args.runs
    output = {
        "ok": ok,
        "feature": args.feature,
        "runs": args.runs,
        "failed": failed,
        "unsettled": unsettled,
        "flags": ["ARCJET_ENV=development (localhost missing client IP)"],
        "metrics": {
            "primary": "data_load_ms",
            "unit": "ms",
            "median": median_total,
            "spread": spread_total,
            "spread_pct": spread_pct,
            "runs_ms": run_totals_ms,
            "breakdown": breakdown,
        },
        "evidence": evidence,
        "error": error_msg,
    }
    print(json.dumps(output))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
