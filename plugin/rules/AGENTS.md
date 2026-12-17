# Antigravity Quota Guard Rules

- Before spawning 3 or more parallel subagents or launching a large batch workflow, check remaining quota with `get_quota_status` (or `python scripts/check_quota.py --save`).
- If any active window is in `RED` (`< 15%`) or `EXHAUSTED` (`0%`), warn the user immediately, report the local reset time, and suggest `/compact`, narrower scope, or switching model groups before proceeding.
- When the user asks to view live quota in the side pane, call `open_quota_hud` so the interactive HUD opens directly inside Antigravity.
