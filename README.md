# Antigravity Quota Radar

[![License: MIT](https://img.shields.io/badge/License-MIT-22d3ee.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-34d399.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero-34d399.svg)](#quick-start)
[![Tests](https://img.shields.io/badge/Tests-17%20passing-34d399.svg)](tests/)
[![MCP App Ready](https://img.shields.io/badge/Antigravity_Plugin-Native_Side_Pane-22d3ee.svg)](#one-command-install--doctor)
[![CI Matrix](https://img.shields.io/badge/CI-Ubuntu_%7C_Windows_%7C_macOS-34d399.svg)](.github/workflows/validate.yml)

**[Ler em Portugues (PT-BR)](README.pt-BR.md)**

> **Renamed from `antigravity-quota-guard` to `antigravity-quota-radar` in v2.0** to avoid name collision with `Yaraill/antigravity-quota-guard` and clearly separate our control-panel approach from hook pipelines. Existing GitHub links redirect automatically.

## See it, prevent it, prove it.

The local-first **quota control panel** for **Google Antigravity** (native side-pane MCP App + Web HUD + CLI), built 100% on the official `agy usage --json` command with **zero external Python dependencies**.

- **See it:** live 5-hour and weekly quota windows in local timezone, burn rate (`%/h`), SVG sparklines, ETA to 0%, and prompt-cache TTL idle state.
- **Prevent it:** pre-flight junk-read guard (lockfiles, minified bundles, logs, large files >250 lines or >16 KB) with 1-click copy instructions, 4-minute cache TTL warning (cold restart vs `/compact`), mid-session prefix-edit guard, and repeat read/search detector. **Warn first, never block by default. Zero keep-alive pings.**
- **Prove it:** local weekly quota autopsy report (Markdown/CSV export) and a runnable per-layer benchmark separating the effect of each guard honestly.

<p align="center">
  <img src="assets/hud-preview.png" alt="Antigravity Quota Radar v2.0 HUD with live Cache TTL warning" width="760" />
</p>

---

## Honest Per-Layer Benchmark (2026-12-18)

Reproduced locally with zero dependencies via `python scripts/benchmark.py` against [tests/fixtures/sample_sessions.jsonl](tests/fixtures/sample_sessions.jsonl) (4 sessions, 15 events). Run it on your own local session logs with `python scripts/benchmark.py --sessions path/to/logs.jsonl`.

| Layer | Raw Uncached Tokens | Saved vs Baseline | Est. 5h Window Impact *(estimate)* |
| :--- | ---: | ---: | ---: |
| `baseline` | 420,600 | -0 (0.0%) | 28.04% *(est.)* |
| `junk_read_guard_only` | 302,620 | -117,980 (28.1%) | 20.17% *(est.)* |
| `cache_warning_only` | 209,220 | -211,380 (50.3%) | 13.95% *(est.)* |
| `all_guards` | 89,140 | -331,460 (78.8%) | 5.94% *(est.)* |

**Honest caveats:**
- Raw uncached tokens are measured directly from the session event log.
- 5h window percentages are labeled **estimates** based on a 1.5M-token reference window.
- Two modeling assumptions sit inside the benchmark math, and both are choices, not measurements: acting on a junk-read warning is modeled as cutting about 85% of that read's tokens (outline or line range instead of the whole file), and a post-`/compact` context is modeled at about 22% of its pre-compact size.
- Because Quota Radar is **warn-first (never blocking by default)**, real-world savings depend on acting on the warnings (using outline/range reads and running `/compact` before a cold restart).

---

## Design Principles

- **Zero dependencies:** Python 3.8+ standard library + plain HTML/JS. No `pip install`, no cloud sync, no telemetry.
- **Fail-open always:** a guard or parser error never blocks your work.
- **Warn first, block never by default:** no intrusive wrappers or forced blocks.
- **No keep-alive pings:** cache protection means warning before TTL lapse and shrinking cold misses, never gaming the server with fake requests.
- **Credit to prior art:** read limits, cache-TTL awareness, and quota autopsies are well-known community ideas (including `zackruce/antigravity-token-guard` and `Yaraill/antigravity-quota-guard`). Our layer focuses on **prediction + native side-pane panel + transparent per-layer proof**.

---

## One-Command Install & Doctor

```bash
git clone https://github.com/ericknas85/antigravity-quota-radar.git
cd antigravity-quota-radar
```

- **Windows (PowerShell):**
  ```powershell
  .\install.ps1
  ```
- **macOS / Linux:**
  ```bash
  chmod +x install.sh && ./install.sh
  ```

Both installers automatically back up any previous config, install the native plugin + global skill, and run `doctor.py` to verify Python, `agy` CLI, live `agy usage --json`, plugin registration, and cache permissions. To uninstall and restore backups: `.\install.ps1 -Uninstall` or `./install.sh --uninstall`.

---

## Quick Start (CLI & Web HUD)

```bash
# 1. Live quota + save session baseline
python skills/antigravity-quota-radar/scripts/check_quota.py --save

# 2. Launch v2.0 Live HUD (See It + Junk-Read Guard + Cache TTL Radar)
python skills/antigravity-quota-radar/scripts/quota_dashboard.py --port 8787

# 3. Run installation & environment doctor
python skills/antigravity-quota-radar/scripts/doctor.py

# 4. Run honest per-layer benchmark on sample or your own logs
python scripts/benchmark.py

# 5. Opt-in bounded command output helper (preserves exit code, saves full local log)
python skills/antigravity-quota-radar/scripts/bounded_run.py -- python -m unittest discover -s tests -v
```

---

## Test Suite (Zero Dependencies)

One command runs all **17 unit and integration tests** covering core quota math, junk-read detection, cache TTL transitions, prefix-edit warnings, repeat detection, weekly autopsy MD/CSV export, per-layer benchmark isolation, bounded command runner, doctor checks, HTTP dashboard endpoints, and MCP JSON-RPC 2.0 contracts:

```bash
python -m unittest discover -s tests -v
```

## License

MIT License. See [LICENSE](LICENSE).
