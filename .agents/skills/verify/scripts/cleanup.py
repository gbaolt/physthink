#!/usr/bin/env python3
"""Stop only processes and remove only temporary state created by drive.py."""

from __future__ import annotations

import argparse
import json
import sys

sys.dont_write_bytecode = True

from common import (
    delete_temp_sessions,
    discover_state_ports,
    log_path,
    read_port_state,
    stop_pid,
    write_port_state,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean up temporary state created by drive.py")
    parser.add_argument("--port", type=int, default=None, help="Clean only state for this port")
    args = parser.parse_args()

    ports = [args.port] if args.port is not None else discover_state_ports()
    stopped_pids: list[int] = []
    deleted_sessions = 0
    errors: list[str] = []

    for port in ports:
        state = read_port_state(port)
        remaining_pid = state["pid"]
        remaining_session = state["session_id"]

        if remaining_pid is not None:
            try:
                if stop_pid(int(remaining_pid)):
                    stopped_pids.append(int(remaining_pid))
                    remaining_pid = None
                else:
                    errors.append(f"port {port}: failed to stop pid {remaining_pid}")
            except Exception as exc:
                errors.append(f"port {port}: stop pid {remaining_pid}: {exc}")

        if remaining_session is not None:
            try:
                deleted_sessions += delete_temp_sessions([str(remaining_session)])
                remaining_session = None
            except Exception as exc:
                errors.append(f"port {port}: delete session {remaining_session}: {exc}")

        try:
            write_port_state(port, pid=remaining_pid, session_id=remaining_session)
        except Exception as exc:
            errors.append(f"port {port}: update state file: {exc}")

        if remaining_pid is None and remaining_session is None:
            srv_log = log_path(port)
            try:
                if srv_log.exists():
                    srv_log.unlink()
            except Exception as exc:
                errors.append(f"port {port}: unlink {srv_log.name}: {exc}")

    ok = len(errors) == 0
    print(
        json.dumps(
            {
                "ok": ok,
                "ports": ports,
                "stopped_pids": stopped_pids,
                "deleted_sessions": deleted_sessions,
                "error": "; ".join(errors) if errors else None,
            }
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
