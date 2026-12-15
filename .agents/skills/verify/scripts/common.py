#!/usr/bin/env python3
"""Shared helpers for PhysThink verification scripts."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import socket
import subprocess
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[4]
STATE_DIR = Path(tempfile.gettempdir()) / "physthink-verify"
STATE_FILE = STATE_DIR / "state.json"
LOG_FILE = STATE_DIR / "server.log"
DEFAULT_PORT = 3101


def load_env(root: Path = REPO_ROOT) -> dict[str, str]:
    env: dict[str, str] = {}
    env_path = root / ".env"
    if not env_path.exists():
        return env
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        env[key.strip()] = val.strip().strip('"').strip("'")
    return env


def is_port_free(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) != 0


def make_signed_session_cookie(token: str, secret: str) -> str:
    sig = base64.b64encode(
        hmac.new(secret.encode("utf-8"), token.encode("utf-8"), hashlib.sha256).digest()
    ).decode("utf-8")
    return urllib.parse.quote(f"{token}.{sig}", safe="")


def run_bun_json(js_code: str, root: Path = REPO_ROOT, timeout: int = 30) -> Any:
    proc = subprocess.run(
        ["bun", "-e", js_code],
        cwd=str(root),
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip()
        raise RuntimeError(f"bun query failed (rc={proc.returncode}): {err[:400]}")
    out = proc.stdout.strip()
    return json.loads(out) if out else None


def read_state() -> dict[str, Any]:
    if not STATE_FILE.exists():
        return {"pids": [], "session_ids": []}
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"pids": [], "session_ids": []}


def write_state(state: dict[str, Any]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def register_pid(pid: int) -> None:
    state = read_state()
    if pid not in state["pids"]:
        state["pids"].append(pid)
    write_state(state)


def unregister_pid(pid: int) -> None:
    state = read_state()
    state["pids"] = [p for p in state["pids"] if p != pid]
    write_state(state)


def register_session_id(session_id: str) -> None:
    state = read_state()
    if session_id not in state["session_ids"]:
        state["session_ids"].append(session_id)
    write_state(state)


def unregister_session_id(session_id: str) -> None:
    state = read_state()
    state["session_ids"] = [s for s in state["session_ids"] if s != session_id]
    write_state(state)


def stop_pid(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        res = subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            text=True,
        )
        return res.returncode == 0
    try:
        os.kill(pid, 15)
        return True
    except ProcessLookupError:
        return False


def discover_fixtures(root: Path = REPO_ROOT) -> dict[str, Any]:
    js = r"""
import pg from 'pg';
const pool = new pg.Pool({ connectionString: process.env.DATABASE_URL });
try {
  const userRes = await pool.query(`
    SELECT u.id, u.role,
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
      AND ($1::text IS NULL OR EXISTS (SELECT 1 FROM enrollment e WHERE e."courseId" = c.id AND e."userId" = $1))
    ORDER BY c."createdAt" DESC
    LIMIT 1
  `, [user?.id ?? null]);

  let course = courseRes.rows[0] ?? null;
  if (!course) {
    const fallbackCourse = await pool.query(`
      SELECT c.id, c.slug,
        (SELECT l.id FROM lesson l
         JOIN chapter ch ON ch.id = l."chapterId"
         WHERE ch."courseId" = c.id
         ORDER BY ch.position ASC, l.position ASC
         LIMIT 1) AS lesson_id
      FROM course c
      WHERE c.status = 'Published'
      ORDER BY c."createdAt" DESC
      LIMIT 1
    `);
    course = fallbackCourse.rows[0] ?? null;
  }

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
    courseId: course?.id ?? null,
    courseSlug: course?.slug ?? null,
    lessonId: course?.lesson_id ?? null,
    workspaceId: workspace?.id ?? null,
  }));
} finally {
  await pool.end();
}
"""
    return run_bun_json(js, root=root)


def create_temp_session(session_id: str, token: str, user_id: str, root: Path = REPO_ROOT) -> None:
    payload = json.dumps({"id": session_id, "token": token, "userId": user_id})
    js = f"""
import pg from 'pg';
const p = {payload};
const pool = new pg.Pool({{ connectionString: process.env.DATABASE_URL }});
try {{
  await pool.query('DELETE FROM "session" WHERE id = $1', [p.id]);
  await pool.query(
    'INSERT INTO "session" (id, "expiresAt", token, "createdAt", "updatedAt", "userId") VALUES ($1, NOW() + interval \\'1 hour\\', $2, NOW(), NOW(), $3)',
    [p.id, p.token, p.userId]
  );
  console.log(JSON.stringify({{ ok: true }}));
}} finally {{
  await pool.end();
}}
"""
    run_bun_json(js, root=root)


def delete_temp_sessions(session_ids: list[str], root: Path = REPO_ROOT) -> int:
    if not session_ids:
        return 0
    payload = json.dumps(session_ids)
    js = f"""
import pg from 'pg';
const ids = {payload};
const pool = new pg.Pool({{ connectionString: process.env.DATABASE_URL }});
try {{
  const res = await pool.query('DELETE FROM "session" WHERE id = ANY($1::text[])', [ids]);
  console.log(JSON.stringify({{ deleted: res.rowCount ?? 0 }}));
}} finally {{
  await pool.end();
}}
"""
    res = run_bun_json(js, root=root)
    return int((res or {}).get("deleted", 0))
