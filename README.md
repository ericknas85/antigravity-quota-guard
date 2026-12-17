# Antigravity Quota Guard

[![License: MIT](https://img.shields.io/badge/License-MIT-22d3ee.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-34d399.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Runtime_Dependencies-Zero-34d399.svg)](#quick-start)
[![MCP App Ready](https://img.shields.io/badge/Antigravity_Plugin-Native_Side_Pane-22d3ee.svg)](#install-as-a-native-antigravity-plugin-recommended)
[![CI Matrix](https://img.shields.io/badge/CI-Ubuntu_%7C_Windows_%7C_macOS-34d399.svg)](.github/workflows/validate.yml)

**[Read in Portuguese / Ler em Portugues (PT-BR)](README.pt-BR.md)**

Real-time **5-hour and weekly quota monitor, burn-rate sparkline HUD, ETA-to-zero forecaster, pre-flight token estimator, and native Antigravity side-pane Plugin (MCP App)** for **Google Antigravity** agents.

Built 100% on top of the official `agy usage --json` CLI with **zero external Python runtime dependencies**.

<p align="center">
  <img src="assets/hud-preview.png" alt="Antigravity Quota Guard Live HUD Preview" width="760" />
</p>

<details>
<summary>View compact 380px side-pane / sidebar mode</summary>
<p align="center">
  <img src="assets/hud-sidebar.png" alt="Antigravity Quota Guard Compact Sidebar Mode" width="360" />
</p>
</details>

---

## Why This Exists

Running parallel subagents, deep codebase audits, or autonomous loops in Antigravity can exhaust a 5-hour or weekly quota window silently until your workflow halts mid-execution.

**Antigravity Quota Guard** solves this across four integrated layers:

1. **Native Antigravity Plugin + Side-Pane MCP App (`plugin/`)**: Opens directly inside Antigravity's native side pane (`+` menu -> **Quota Guard**) or full-page sidebar using a zero-dependency Python MCP server and the official `@modelcontextprotocol/ext-apps` SDK.
2. **Pre-Flight Agent Skill + Guardrail Rules (`SKILL.md` + `AGENTS.md`)**: Teaches your agent to check quota before spawning parallel subagents, warn on `YELLOW`/`RED` thresholds, and suggest `/compact` or switching model groups.
3. **Burn-Rate Sparklines, ETA-to-Zero & Token Estimator (`check_quota.py`)**: Tracks rolling JSONL history, computes burn rate (`%/h`) and estimated time until `0%`, measures exact per-task delta (`--save` / `--diff`), and estimates pre-flight token load (`--estimate`).
4. **Standalone Live Web HUD (`quota_dashboard.py`)**: Local dark-mode dashboard (`http://127.0.0.1:8787`) with live SVG sparklines, reset countdowns, pre-flight token calculator, optional Web Audio alert on `YELLOW`/`RED`, EN/PT-BR toggle, and `340px` sidebar layout.

```mermaid
flowchart LR
    A[Official agy CLI<br/>agy usage --json] --> B[check_quota.py<br/>Thresholds + History + Burn Rate + Token Estimator]
    B --> C[Native Antigravity Plugin<br/>mcp_server.py + Side-Pane MCP App]
    B --> D[Agent Skill & Rules<br/>Pre-flight guardrails]
    B --> E[quota_dashboard.py<br/>Standalone HUD at 127.0.0.1:8787]
```

---

## Before vs. After

| Capability | Default `agy usage` | Antigravity Quota Guard |
| :--- | :--- | :--- |
| Reset timestamps | Raw UTC JSON | Local timezone + live 1s countdown |
| Native side-pane HUD | Not available | Built-in Antigravity Plugin (MCP App) + Web HUD |
| Per-task burn rate | Manual math | `--save` / `--diff` + similar runs left |
| Trend & ETA to 0% | None | Rolling JSONL history + SVG sparkline + `%/h` ETA |
| Pre-flight token weight | None | `--estimate` for prompts, files, and subagent fan-outs |
| Proactive agent guardrails | None | Validated `SKILL.md` + `AGENTS.md` + `--strict` exit codes |

---

## Prerequisites

1. **Python 3.8+** installed (zero `pip install` needed).
2. **Official Antigravity CLI (`agy`)** installed and authenticated:
   ```bash
   agy login
   agy usage --json
   ```

---

## Quick Start

### Option 1: Install as a Native Antigravity Plugin (Recommended)

Gives you the **native Side-Pane HUD (`+` -> Quota Guard)**, MCP tools (`open_quota_hud`, `get_quota_status`, `reset_quota_baseline`, `estimate_task_tokens`), global skill, and pre-flight guardrail rule in one unit.

```bash
git clone https://github.com/ericknas85/antigravity-quota-guard.git
cd antigravity-quota-guard
```

- **Windows (PowerShell)**:
  ```powershell
  Copy-Item -Recurse -Force "plugin" "$env:USERPROFILE\.gemini\config\plugins\antigravity-quota-guard"
  ```
- **macOS / Linux**:
  ```bash
  cp -r plugin ~/.gemini/config/plugins/antigravity-quota-guard
  ```

Open **Customizations / Plugins** in Antigravity to enable `antigravity-quota-guard`, then click **`+` -> Quota Guard** in the side pane or ask your agent: *"Open the Quota Guard HUD."*

---

### Option 2: Run the Standalone CLI & Web HUD (No Plugin Needed)

```bash
# 1. Instant quota check with local reset countdown & burn rate
python skills/antigravity-quota-guard/scripts/check_quota.py

# 2. Measure exact burn rate of a heavy task
python skills/antigravity-quota-guard/scripts/check_quota.py --save
# ... run your agent workflow ...
python skills/antigravity-quota-guard/scripts/check_quota.py --diff

# 3. Estimate pre-flight token load for a folder or prompt
python skills/antigravity-quota-guard/scripts/check_quota.py --estimate ./src --subagents 4 --turns 6
python skills/antigravity-quota-guard/scripts/check_quota.py --estimate-text "Audit all API endpoints" --subagents 2

# 4. Automation / CI strict exit codes (2 = RED, 3 = EXHAUSTED)
python skills/antigravity-quota-guard/scripts/check_quota.py --json
python skills/antigravity-quota-guard/scripts/check_quota.py --strict

# 5. Launch the live dark-mode web HUD (auto-refreshes, SVG sparklines, audio alerts)
python skills/antigravity-quota-guard/scripts/quota_dashboard.py --port 8787
```

---

### Option 3: Install as a Standalone Global Skill

- **Windows (PowerShell)**:
  ```powershell
  Copy-Item -Recurse -Force "skills\antigravity-quota-guard" "$env:USERPROFILE\.gemini\config\skills\antigravity-quota-guard"
  ```
- **macOS / Linux**:
  ```bash
  cp -r skills/antigravity-quota-guard ~/.gemini/config/skills/antigravity-quota-guard
  ```

---

## Automated Tests

All unit, HTTP dashboard, MCP JSON-RPC 2.0 protocol, and manifest hygiene tests run with zero external dependencies:

```bash
python -m unittest discover -s tests -v
```

GitHub Actions automatically validates the full suite on **Ubuntu, Windows, and macOS**.

---

## Repository Structure

```text
antigravity-quota-guard/
├── .github/workflows/validate.yml
├── plugin/                                # Ready-to-install native Antigravity Plugin
│   ├── plugin.json
│   ├── mcp_config.json
│   ├── assets/logo.svg
│   ├── bin/mcp_server.py                  # Zero-dependency Python MCP stdio server
│   ├── rules/AGENTS.md
│   ├── skills/antigravity-quota-guard/
│   └── ui/hud.html                        # Self-contained MCP App HUD (official SDK)
├── skills/
│   └── antigravity-quota-guard/
│       ├── SKILL.md                       # Validated Agent Skill
│       └── scripts/
│           ├── check_quota.py             # Core engine, CLI, history & token estimator
│           └── quota_dashboard.py         # Standalone live web HUD server
├── tests/
│   └── test_quota_guard.py                # Unit + HTTP + MCP integration tests
├── CONTRIBUTING.md
├── LICENSE
├── README.md
└── README.pt-BR.md
```

---

## More Open-Source Repositories by Erick Nascimento

- [ops-agent-skills](https://github.com/ericknas85/ops-agent-skills) - 6 battle-tested Agent Skills for Operations, RevOps, Process Architecture, ROI, SOPs, and LGPD.
- [whatsapp-ai-ops-skills](https://github.com/ericknas85/whatsapp-ai-ops-skills) - 6 production Agent Skills for WhatsApp AI Operations (stateful flows, anti-ban, anti-hallucination, LGPD, no-show reduction, stack TCO).
- [shopify-ai-ops-skills](https://github.com/ericknas85/shopify-ai-ops-skills) - 6 Agent Skills for D2C Shopify AI Operations (catalog GraphQL pipeline, CRO, SEO/GEO, metafields, unit economics, WhatsApp recovery).
- [open-youtube-factory](https://github.com/ericknas85/open-youtube-factory) - End-to-end automated YouTube production pipeline and Agent Skill.

---

## License

MIT License. See [LICENSE](LICENSE) for details.
