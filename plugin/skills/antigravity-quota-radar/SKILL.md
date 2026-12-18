---
name: antigravity-quota-radar
description: "See it, prevent it, prove it: live 5-hour and weekly Antigravity quota radar via official agy usage --json, junk-read and cache TTL prevention, weekly quota autopsy, honest per-layer benchmark, bounded command output helper, doctor check, and native Antigravity MCP App side pane. Use before heavy multi-agent workflows, when quota warnings appear, or when auditing where uncached tokens went."
---

# Antigravity Quota Radar

Local-first quota control panel for Google Antigravity built on the official `agy usage --json` CLI with **zero external Python dependencies**.

## Positioning: See It, Prevent It, Prove It

- **See it:** 5-hour and weekly quota windows in local time, burn rate (`%/h`), SVG sparklines, ETA to 0%, and cache TTL idle state.
- **Prevent it:** pre-flight junk-read guard (lockfiles, minified bundles, large files), 4-minute cache TTL warning (cold restart vs `/compact`), mid-session prefix-edit guard, and repeat read/search detector. Always **warn-first, never block by default**, zero keep-alive pings.
- **Prove it:** local weekly quota autopsy report (Markdown/CSV export) and a runnable per-layer benchmark separating `baseline`, `junk_read_guard_only`, `cache_warning_only`, and `all_guards`.

## Quick Commands

```bash
# 1. Check live quota + save session baseline
python scripts/check_quota.py --save

# 2. Measure burn rate after a heavy task
python scripts/check_quota.py --diff

# 3. Estimate pre-flight tokens for a prompt or directory
python scripts/check_quota.py --estimate ./src --subagents 3 --turns 6

# 4. Launch the live v2.0 Web HUD (See It / Prevent It / Prove It)
python scripts/quota_dashboard.py --port 8787

# 5. Run environment & installation doctor
python scripts/doctor.py

# 6. Opt-in bounded command output helper (preserves exit code, saves full log)
python scripts/bounded_run.py -- python -m unittest discover -s tests -v
```

## MCP Tools (Native Side-Pane Plugin)

When installed as a native Antigravity plugin (`plugin/`), use:
- `open_quota_radar`: opens the interactive Quota Radar HUD in the side pane.
- `get_quota_status`: returns live 5h/weekly quota, burn rate, ETA, and guardrails.
- `scan_junk_reads`: scans target paths for lockfiles, minified bundles, logs, and large files with 1-click cheaper instructions.
- `check_cache_ttl`: evaluates active session idle time against the 5-minute cache TTL (4m warn / 5m cold) without sending any keep-alive requests.
- `get_quota_autopsy`: aggregates local session logs into cold-miss share, ranked sessions, and Markdown/CSV exports.
- `estimate_task_tokens`: estimates prompt/path token weight before spawning subagents.
- `reset_quota_baseline`: resets the session burn baseline.
- `run_doctor`: checks Python, `agy` CLI, plugin registration, skill path, and cache permissions.

## Guardrail Thresholds

| Zone | Remaining Quota | Recommended Action |
| :--- | :--- | :--- |
| `GREEN` | `>= 35%` | Safe for normal and parallel subagent work. |
| `YELLOW` | `15% - 34%` | Warn user, avoid unnecessary fan-out, scan for junk reads first. |
| `RED` | `1% - 14%` | Warn immediately, show local reset time, suggest `/compact` or smaller scope. |
| `EXHAUSTED` | `0%` | Stop heavy tasks on that model group, report exact local reset time, suggest switching groups. |

## Definition of Done

- Live quota windows reported in local timezone with countdown and traffic-light status.
- Pre-flight warnings (junk reads, cache TTL, prefix edits) surfaced clearly without blocking user edits or sending keep-alive requests.
- Local autopsy or benchmark outputs state raw uncached tokens first and label any quota percentage as an estimate.

