---
name: antigravity-quota-guard
description: Check Antigravity 5-hour and weekly quota limits via official `agy usage --json`, track session burn rate (--save/--diff), estimate pre-flight token weight (--estimate), and launch a live HUD sidebar dashboard or native Antigravity MCP App side pane. Use before heavy multi-agent workflows, when quota warnings appear, or when the user asks about remaining tokens, limits, or reset times.
---

# Antigravity Quota Guard

Monitor real-time Antigravity account limits using the official `agy` CLI (`agy usage --json`). Protect long-running sessions from mid-task quota lockouts by checking remaining capacity before spawning parallel subagents, estimating prompt/codebase token weight, tracking burn rate + ETA to 0%, and opening a live HUD in either the native Antigravity side pane or a local browser sidebar.

## Scope & Safety Rules

- Read quota exclusively through the official `agy usage --json` CLI.
- Keep all credentials, OAuth tokens, and local Antigravity internals untouched.
- Convert UTC `reset_time` timestamps into the user's local timezone plus a human-readable countdown.

## Traffic-Light Thresholds

Classify every active quota bucket (`5h` and `weekly`) using these thresholds:

| Status | Remaining Quota | Recommended Action |
| :--- | :--- | :--- |
| **GREEN** | `>= 35%` | Proceed normally; parallel subagents and deep research are safe. |
| **YELLOW** | `15% - 34%` | Warn the user; prefer focused single-agent steps over wide parallel fan-outs. |
| **RED** | `1% - 14%` | Pause before heavy work; recommend `/compact`, smaller scope, or switching model group. |
| **EXHAUSTED** | `0%` or `disabled` | Report exact local reset time and countdown; switch to an available model group or wait. |

## Core Workflows

### 1. Pre-Flight Quota Check (Before Heavy Tasks)

Before launching 2+ parallel subagents, large codebase refactors, or batch research, run:

```bash
python scripts/check_quota.py --save
```

Report a concise table showing each model group, window (`5h`, `weekly`), remaining percentage, traffic-light status, burn rate / ETA to 0%, and local reset time + countdown.

### 2. Post-Task Burn Rate Tracking

After completing a heavy step or research batch, measure exact consumption against the saved baseline:

```bash
python scripts/check_quota.py --diff
```

Report the delta consumed (`before -> after`) and the estimated number of similar runs remaining in each active window.

### 3. Pre-Flight Token Weight Estimation

Before passing a large prompt or folder into a multi-agent workflow, estimate its token footprint and weight tier (`LIGHT`, `MODERATE`, `HEAVY`, `EXTREME`):

```bash
python scripts/check_quota.py --estimate ./src --subagents 4 --turns 6
python scripts/check_quota.py --estimate-text "Audit all API routes..." --subagents 2
```

### 4. Live Visual HUD (Native Side Pane or Local Web Sidebar)

- **If the `antigravity-quota-guard` Plugin is enabled**: call the MCP tool `open_quota_hud` to open the live sparkline HUD directly inside Antigravity's native side pane.
- **Standalone / Web Sidebar mode**: launch the zero-dependency local server:

```bash
python scripts/quota_dashboard.py --port 8787
```

Share `http://127.0.0.1:8787` with the user. The HUD auto-refreshes (`15s / 30s / 60s / 120s`), renders live SVG burn-rate sparklines + ETA to 0%, includes an interactive token estimator and optional audio alert on `YELLOW/RED`, supports EN/PT-BR toggle, and adapts down to a `340px` sidebar width.

### 5. Structured JSON & Strict Exit Codes (Automation / Hooks)

```bash
python scripts/check_quota.py --json
python scripts/check_quota.py --strict
```

`--strict` returns exit code `2` on `RED` and `3` on `EXHAUSTED`.

## Handling Missing `agy` CLI

If `check_quota.py` reports that `agy` is not found:

1. Inform the user that the official Antigravity CLI (`agy`) is required.
2. Direct them to install the CLI from Antigravity settings (or add `%LOCALAPPDATA%\agy\bin` on Windows / `~/.local/bin` on macOS and Linux to `PATH`) and run `agy login`.
3. Stop and wait for the user to confirm installation before retrying.

## Concrete Example

**User asks:** "Check my Antigravity quota before we launch 4 research subagents."

**Agent runs:** `python scripts/check_quota.py --save`

**Expected response:**

```text
Antigravity Quota Status (2026-12-17 09:35 local)

| Model Group           | Window | Remaining | Status    | Resets In (Local Time)        |
| --------------------- | ------ | --------- | --------- | ----------------------------- |
| Gemini Models         | 5h     | 73.1%     | GREEN     | 3h 52m (17/12 13:27)          |
| Gemini Models         | weekly | 44.6%     | GREEN     | 4d 8h 20m (21/12 17:55)       |
| Claude and GPT models | weekly | 0.0%      | EXHAUSTED | 1d 1h 43m (18/12 11:18)       |

Recommendation: Gemini Models are GREEN on both windows. Baseline saved; safe to launch the 4 subagents. Run `--diff` afterward to measure exact burn rate.
```

## Definition of Done

A quota check or monitoring request is complete when:

- [ ] Official `agy usage --json` was queried via `scripts/check_quota.py` or `get_quota_status` (or a clear install instruction was provided if `agy` is missing).
- [ ] Every active model group displays remaining percentage, traffic-light status, and local reset time + countdown.
- [ ] Actionable guidance matches the worst active status (proceed, narrow scope, `/compact`, or switch model group).
- [ ] If the user requested burn-rate tracking, token estimation, or live HUD monitoring, `--save`/`--diff`, `--estimate`, `open_quota_hud`, or `http://127.0.0.1:8787` was executed and verified.
