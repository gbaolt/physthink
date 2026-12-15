---
name: verify
description: Verify PhysThink Next.js web app features and measure real data-loading latency and wire bytes against the production build.
---

Last verified commit: 89dd42264b8c272fabd07ef35a8f5cb49d1a7244

# Verify PhysThink

Run against the production build (`bun run build` must exist before running). Scripts run `next start` on an isolated port (`3101` by default) with `ARCJET_ENV=development` (localhost lacks a client IP header) and store temporary process/session state in the OS temp dir (`physthink-verify`). Evidence screenshots are written to the directory passed to `--screenshots` (never deleted by `cleanup`).

## Commands

- Doctor: `python .agents/skills/verify/scripts/doctor.py`
- Drive: `python .agents/skills/verify/scripts/drive.py --feature <name> --runs 5 --screenshots <dir>`
- Cleanup: `python .agents/skills/verify/scripts/cleanup.py` (pass `--port <n>` to target one port)

## Mapped features

| Feature | Command | Source paths | Notes |
| --- | --- | --- | --- |
| `data-loading` | `python .agents/skills/verify/scripts/drive.py --feature data-loading --runs 5` | `app/(home)/courses/`, `app/dashboard/`, `app/admin/courses/`, `app/server/`, `app/middleware/`, `proxy.ts` | Cold + warm data-load ms and wire bytes across all 9 SSR data routes. |
| `courses` | `python .agents/skills/verify/scripts/drive.py --feature courses --runs 1` | `app/(home)/courses/`, `app/server/course/` | Course catalog and course preview with enrollment status. |
| `dashboard` | `python .agents/skills/verify/scripts/drive.py --feature dashboard --runs 1` | `app/dashboard/`, `app/server/course/`, `app/server/lesson/` | Dashboard enrolled/available courses, course overview, lesson view. |
| `workspace` | `python .agents/skills/verify/scripts/drive.py --feature workspace --runs 1` | `app/dashboard/workspace/`, `app/server/workspace/` | Workspace list (`workspace-editor` requires SSR prefetch or non-bot client due to Arcjet `detectBot`). |
| `admin-courses` | `python .agents/skills/verify/scripts/drive.py --feature admin-courses --runs 1` | `app/admin/courses/`, `app/middleware/admin.ts`, `app/server/course/` | Admin course list, course editor, lesson configuration. |

## Proof rules

1. Always run `doctor` before `drive`, and `cleanup` after every `drive` run.
2. Drive the real user path against the production build; never weaken an assertion to make a run pass.
3. Confirm every path listed in `evidence` still exists on disk after `cleanup`.
4. Only one `drive` instance per port; pass `--port <n>` for parallel runs.
