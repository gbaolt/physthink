#!/usr/bin/env python3
"""Stop only processes and remove only temporary state created by drive.py."""

from __future__ import annotations

import json
import sys

sys.dont_write_bytecode = True

from common import (
    LOG_FILE,
    STATE_FILE,
    delete_temp_sessions,
    read_state,
    stop_pid,
)


def main() -> int:
    state = read_state()
    stopped_pids: list[int] = []
    deleted_sessions = 0
    errors: list[str] = []

    for pid in state.get("pids", []):
        try:
            if stop_pid(int(pid)):
                stopped_pids.append(int(pid))
        except Exception as exc:
            errors.append(f"stop pid {pid}: {exc}")

    session_ids = state.get("session_ids", [])
    if session_ids:
        try:
            deleted_sessions = delete_temp_sessions(session_ids)
        except Exception as exc:
            errors.append(f"delete sessions: {exc}")

    for path in (STATE_FILE, LOG_FILE):
        try:
            if path.exists():
                path.unlink()
        except Exception as exc:
            errors.append(f"unlink {path.name}: {exc}")

    ok = len(errors) == 0
    print(
        json.dumps(
            {
                "ok": ok,
                "stopped_pids": stopped_pids,
                "deleted_sessions": deleted_sessions,
                "error": "; ".join(errors) if errors else None,
            }
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
