#!/usr/bin/env python3
"""Shared helpers for PhysThink verification scripts."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import signal
import socket
import subprocess
import tempfile
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[4]
STATE_DIR = Path(tempfile.gettempdir()) / "physthink-verify"
DEFAULT_PORT = 3101


@dataclass(frozen=True)
class Fixtures:
    user_id: str | None
    enrollments: int
    course_id: str | None
    course_slug: str | None
    lesson_id: str | None
    workspace_id: str | None

    def missing_fields(self, require_enrollment: bool = True) -> list[str]:
        missing: list[str] = []
        if not self.user_id:
            missing.append("userId")
        if require_enrollment and self.enrollments <= 0:
            missing.append("enrollments")
        if not self.course_id:
            missing.append("courseId")
        if not self.course_slug:
            missing.append("courseSlug")
        if not self.lesson_id:
            missing.append("lessonId")
        if not self.workspace_id:
            missing.append("workspaceId")
        return missing


_UNSET: Any = object()


def state_path(port: int) -> Path:
    return STATE_DIR / f"state-{port}.json"


def log_path(port: int) -> Path:
    return STATE_DIR / f"server-{port}.log"


def discover_state_ports() -> list[int]:
    if not STATE_DIR.exists():
        return []
    ports: set[int] = set()
    for pattern, prefix in (("state-*.json", "state-"), ("server-*.log", "server-")):
        for path in STATE_DIR.glob(pattern):
            suffix = path.stem.removeprefix(prefix)
            if suffix.isdigit():
                ports.add(int(suffix))
    return sorted(ports)


def _parse_env_file(path: Path) -> dict[str, str]:
    parsed: dict[str, str] = {}
    if not path.exists():
        return parsed
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        parsed[key.strip()] = val.strip().strip('"').strip("'")
    return parsed


def load_env(root: Path = REPO_ROOT) -> dict[str, str]:
    env = _parse_env_file(root / ".env")
    env.update(_parse_env_file(root / ".env.local"))
    for key, val in os.environ.items():
        if val:
            env[key] = val
    return env


def is_port_free(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) != 0


def wait_for_port_free(port: int, timeout: float = 5.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if is_port_free(port):
            return True
        time.sleep(0.1)
    return is_port_free(port)


def make_signed_session_cookie(token: str, secret: str) -> str:
    sig = base64.b64encode(
        hmac.new(secret.encode("utf-8"), token.encode("utf-8"), hashlib.sha256).digest()
    ).decode("utf-8")
    return urllib.parse.quote(f"{token}.{sig}", safe="")


def run_pg_json(body_js: str, payload: Any = None, root: Path = REPO_ROOT, timeout: int = 30) -> Any:
    wrapper = (
        "import pg from 'pg';\n"
        "const raw = await new Response(Bun.stdin.stream()).text();\n"
        "const payload = raw.trim() ? JSON.parse(raw) : null;\n"
        "const pool = new pg.Pool({ connectionString: process.env.DATABASE_URL });\n"
        "try {\n"
        f"{body_js}\n"
        "} finally {\n"
        "  await pool.end();\n"
        "}\n"
    )
    proc = subprocess.run(
        ["bun", "-e", wrapper],
        cwd=str(root),
        input=json.dumps(payload) if payload is not None else "",
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip()
        raise RuntimeError(f"bun pg query failed (rc={proc.returncode}): {err[:400]}")
    out = proc.stdout.strip()
    return json.loads(out) if out else None


def read_port_state(port: int) -> dict[str, Any]:
    path = state_path(port)
    if not path.exists():
        return {"port": port, "pid": None, "session_id": None}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {
            "port": int(data.get("port", port)),
            "pid": data.get("pid"),
            "session_id": data.get("session_id"),
        }
    except Exception:
        return {"port": port, "pid": None, "session_id": None}


def write_port_state(
    port: int,
    *,
    pid: Any = _UNSET,
    session_id: Any = _UNSET,
) -> None:
    current = read_port_state(port)
    next_pid = current["pid"] if pid is _UNSET else pid
    next_session_id = current["session_id"] if session_id is _UNSET else session_id

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    path = state_path(port)
    if next_pid is None and next_session_id is None:
        if path.exists():
            path.unlink()
        return
    path.write_text(
        json.dumps({"port": port, "pid": next_pid, "session_id": next_session_id}, indent=2),
        encoding="utf-8",
    )


def _signal_posix_target(pid: int, sig: int) -> bool:
    try:
        pgid = os.getpgid(pid)
        if pgid == pid and pgid != os.getpgrp():
            os.killpg(pgid, sig)
        else:
            os.kill(pid, sig)
        return True
    except ProcessLookupError:
        return True
    except PermissionError:
        return False


def stop_pid(pid: int) -> bool:
    if pid <= 0:
        return True
    if os.name == "nt":
        res = subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            text=True,
        )
        # Return code 128 on Windows means process was already gone.
        return res.returncode in (0, 128)
    if not _signal_posix_target(pid, signal.SIGTERM):
        return False

    deadline = time.time() + 5.0
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
            time.sleep(0.1)
        except ProcessLookupError:
            return True
        except PermissionError:
            return False
    return _signal_posix_target(pid, signal.SIGKILL)


def stop_process(proc: subprocess.Popen[str]) -> bool:
    if proc.poll() is not None:
        return True
    if os.name == "nt":
        stopped = stop_pid(proc.pid)
        try:
            proc.wait(timeout=5)
            return stopped and proc.poll() is not None
        except subprocess.TimeoutExpired:
            return False

    if not _signal_posix_target(proc.pid, signal.SIGTERM):
        return False
    try:
        proc.wait(timeout=5)
        return True
    except subprocess.TimeoutExpired:
        if not _signal_posix_target(proc.pid, signal.SIGKILL):
            return False
        try:
            proc.wait(timeout=5)
            return True
        except subprocess.TimeoutExpired:
            return False


def discover_fixtures(root: Path = REPO_ROOT) -> Fixtures:
    body = r"""
  const userRes = await pool.query(`
    SELECT u.id,
      (SELECT count(*)::int FROM enrollment e WHERE e."userId" = u.id) AS enrollments,
      (SELECT count(*)::int FROM workspace w WHERE w."userId" = u.id) AS workspaces
    FROM "user" u
    WHERE u.role = 'admin'
    ORDER BY (CASE WHEN (SELECT count(*) FROM enrollment e WHERE e."userId" = u.id) > 0
                    AND (SELECT count(*) FROM workspace w WHERE w."userId" = u.id) > 0
              THEN 0 ELSE 1 END),
             workspaces DESC, enrollments DESC
    LIMIT 1
  `);
  const user = userRes.rows[0] ?? null;

  const courseRes = await pool.query(`
    SELECT c.id, c.slug,
      (SELECT l.id FROM lesson l
       JOIN chapter ch ON ch.id = l."chapterId"
       WHERE ch."courseId" = c.id
       ORDER BY ch.position ASC, l.position ASC
       LIMIT 1) AS lesson_id
    FROM course c
    WHERE c.status = 'Published'
      AND EXISTS (SELECT 1 FROM chapter ch JOIN lesson l ON l."chapterId" = ch.id WHERE ch."courseId" = c.id)
    ORDER BY (CASE WHEN $1::text IS NOT NULL
                    AND EXISTS (SELECT 1 FROM enrollment e WHERE e."courseId" = c.id AND e."userId" = $1)
              THEN 0 ELSE 1 END),
             c."createdAt" DESC
    LIMIT 1
  `, [user?.id ?? null]);
  const course = courseRes.rows[0] ?? null;

  let workspace = null;
  if (user) {
    const wsRes = await pool.query(`
      SELECT w.id
      FROM workspace w
      WHERE w."userId" = $1
      ORDER BY (SELECT count(*) FROM workspace_message m WHERE m."workspaceId" = w.id) DESC,
               length(COALESCE(w."sceneData"::text, '')) DESC,
               w."updatedAt" DESC
      LIMIT 1
    `, [user.id]);
    workspace = wsRes.rows[0] ?? null;
  }

  console.log(JSON.stringify({
    userId: user?.id ?? null,
    enrollments: user?.enrollments ?? 0,
    courseId: course?.id ?? null,
    courseSlug: course?.slug ?? null,
    lessonId: course?.lesson_id ?? null,
    workspaceId: workspace?.id ?? null,
  }));
"""
    raw = run_pg_json(body, root=root) or {}
    return Fixtures(
        user_id=raw.get("userId"),
        enrollments=int(raw.get("enrollments") or 0),
        course_id=raw.get("courseId"),
        course_slug=raw.get("courseSlug"),
        lesson_id=raw.get("lessonId"),
        workspace_id=raw.get("workspaceId"),
    )


def create_temp_session(session_id: str, token: str, user_id: str, root: Path = REPO_ROOT) -> None:
    body = r"""
  await pool.query('DELETE FROM "session" WHERE id = $1', [payload.id]);
  await pool.query(
    `INSERT INTO "session" (id, "expiresAt", token, "createdAt", "updatedAt", "userId")
     VALUES ($1, NOW() + interval '1 hour', $2, NOW(), NOW(), $3)`,
    [payload.id, payload.token, payload.userId]
  );
  console.log(JSON.stringify({ ok: true }));
"""
    run_pg_json(body, payload={"id": session_id, "token": token, "userId": user_id}, root=root)


def delete_temp_sessions(session_ids: list[str], root: Path = REPO_ROOT) -> int:
    if not session_ids:
        return 0
    body = r"""
  const res = await pool.query('DELETE FROM "session" WHERE id = ANY($1::text[])', [payload]);
  console.log(JSON.stringify({ deleted: res.rowCount ?? 0 }));
"""
    res = run_pg_json(body, payload=session_ids, root=root)
    return int((res or {}).get("deleted", 0))
