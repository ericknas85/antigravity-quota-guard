# Antigravity Quota Radar Rules (v2.0 - See It, Prevent It, Prove It)

- Before spawning 3 or more parallel subagents or launching a large batch workflow, check remaining quota with `get_quota_status` (or `python scripts/check_quota.py --save`).
- Before reading large directories, lockfiles, minified bundles, or logs, prefer `scan_junk_reads` (or outline/line ranges) to avoid unnecessary uncached token burn.
- If any active window is in `RED` (`< 15%`) or `EXHAUSTED` (`0%`), warn the user immediately, report the local reset time, and suggest `/compact`, narrower scope, or switching model groups before proceeding.
- Warn first, never block edits or reads by default. Never issue keep-alive pings or fake requests to preserve cache.
- When the user asks to view the live quota radar in the side pane, call `open_quota_radar` so the interactive HUD opens directly inside Antigravity.
