# Antigravity Quota Guard

[![License: MIT](https://img.shields.io/badge/License-MIT-22d3ee.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-34d399.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencias-Zero-34d399.svg)](#inicio-rapido)
[![MCP App Ready](https://img.shields.io/badge/Plugin_Antigravity-Painel_Lateral_Nativo-22d3ee.svg)](#opcao-1-instalar-como-plugin-nativo-do-antigravity-recomendado)
[![CI Matrix](https://img.shields.io/badge/CI-Ubuntu_%7C_Windows_%7C_macOS-34d399.svg)](.github/workflows/validate.yml)

**[Read in English](README.md)**

Monitor em tempo real de **cotas de 5 horas e semanais, HUD com sparkline de consumo, previsao de tempo ate zerar (ETA), estimador pre-voo de tokens e Plugin nativo do Antigravity (MCP App)** para agentes no **Google Antigravity**.

Construido 100% sobre o comando oficial `agy usage --json` com **zero dependencias externas em Python**.

<p align="center">
  <img src="assets/hud-preview.png" alt="Previa ao vivo do Antigravity Quota Guard HUD" width="760" />
</p>

<details>
<summary>Ver modo compacto lateral (sidebar 380px)</summary>
<p align="center">
  <img src="assets/hud-sidebar.png" alt="Antigravity Quota Guard Modo Sidebar Compacto" width="360" />
</p>
</details>

---

## Por Que Este Projeto Existe

Rodar subagentes em paralelo, auditorias pesadas ou loops autonomos no Antigravity pode esgotar a janela de 5 horas ou a cota semanal sem aviso ate a tarefa travar no meio.

O **Antigravity Quota Guard** resolve isso em quatro camadas integradas:

1. **Plugin Nativo + MCP App no Painel Lateral (`plugin/`)**: Abre direto dentro do painel lateral do Antigravity (menu `+` -> **Quota Guard**) ou na barra lateral esquerda, usando um servidor MCP em Python puro (zero dependencias) e o SDK oficial `@modelcontextprotocol/ext-apps`.
2. **Agent Skill Pre-Voo + Regras de Guardrail (`SKILL.md` + `AGENTS.md`)**: Ensina seu agente a checar a cota antes de lancar subagentes em paralelo, alertar nas zonas `YELLOW`/`RED` e sugerir `/compact` ou troca de grupo de modelo.
3. **Sparklines de Burn Rate, ETA ate 0% e Estimador de Tokens (`check_quota.py`)**: Grava historico continuo em JSONL, calcula taxa de consumo (`%/h`) e tempo estimado ate zerar, mede o delta exato por tarefa (`--save` / `--diff`) e estima o peso em tokens antes de rodar (`--estimate`).
4. **HUD Web Standalone (`quota_dashboard.py`)**: Dashboard local em modo escuro (`http://127.0.0.1:8787`) com graficos sparkline SVG, contagem regressiva ao vivo, calculadora pre-voo de tokens, alerta sonoro opcional (Web Audio) em `YELLOW`/`RED`, troca `PT-BR / EN` e layout de painel lateral (`340px`).

```mermaid
flowchart LR
    A[CLI Oficial agy<br/>agy usage --json] --> B[check_quota.py<br/>Semaforo + Historico + Burn Rate + Estimador]
    B --> C[Plugin Nativo Antigravity<br/>mcp_server.py + MCP App Lateral]
    B --> D[Agent Skill e Regras<br/>Guardrails pre-voo]
    B --> E[quota_dashboard.py<br/>HUD Web em 127.0.0.1:8787]
```

---

## Antes vs. Depois

| Recurso | `agy usage` padrao | Antigravity Quota Guard |
| :--- | :--- | :--- |
| Horarios de reset | JSON bruto em UTC | Fuso local + contagem regressiva 1s |
| HUD no painel lateral | Nao existe | Plugin Nativo (MCP App) + HUD Web |
| Consumo por tarefa | Conta manual | `--save` / `--diff` + rodadas restantes |
| Tendencia e ETA ate 0% | Nenhum | Historico JSONL + sparkline SVG + `%/h` |
| Peso pre-voo de tokens | Nenhum | `--estimate` para prompts, pastas e subagentes |
| Guardrails proativos | Nenhum | `SKILL.md` + `AGENTS.md` + `--strict` |

---

## Pre-Requisitos

1. **Python 3.8+** instalado (nao precisa de `pip install`).
2. **CLI oficial do Antigravity (`agy`)** instalada e autenticada:
   ```bash
   agy login
   agy usage --json
   ```

---

## Inicio Rapido

### Opcao 1: Instalar Como Plugin Nativo do Antigravity (Recomendado)

Entrega o **HUD nativo no painel lateral (`+` -> Quota Guard)**, ferramentas MCP (`open_quota_hud`, `get_quota_status`, `reset_quota_baseline`, `estimate_task_tokens`), skill global e regra de pre-voo em um unico pacote.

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

Abra **Customizations / Plugins** no Antigravity para ativar `antigravity-quota-guard` e clique em **`+` -> Quota Guard** no painel lateral, ou peca ao agente: *"Abra o HUD do Quota Guard."*

---

### Opcao 2: Usar via CLI e HUD Web Standalone (Sem Plugin)

```bash
# 1. Consulta rapida com horario local, countdown e burn rate
python skills/antigravity-quota-guard/scripts/check_quota.py

# 2. Medir consumo exato de uma tarefa pesada
python skills/antigravity-quota-guard/scripts/check_quota.py --save
# ... execute seu fluxo no agente ...
python skills/antigravity-quota-guard/scripts/check_quota.py --diff

# 3. Estimar peso em tokens antes de rodar uma pasta ou prompt
python skills/antigravity-quota-guard/scripts/check_quota.py --estimate ./src --subagents 4 --turns 6
python skills/antigravity-quota-guard/scripts/check_quota.py --estimate-text "Audite todas as rotas da API" --subagents 2

# 4. Saida JSON e exit codes estritos para automacoes (2 = RED, 3 = EXHAUSTED)
python skills/antigravity-quota-guard/scripts/check_quota.py --json
python skills/antigravity-quota-guard/scripts/check_quota.py --strict

# 5. Iniciar o HUD Web em tempo real (sparkline SVG, ETA, alertas sonoros)
python skills/antigravity-quota-guard/scripts/quota_dashboard.py --port 8787
```

---

### Opcao 3: Instalar Apenas Como Skill Global

- **Windows (PowerShell)**:
  ```powershell
  Copy-Item -Recurse -Force "skills\antigravity-quota-guard" "$env:USERPROFILE\.gemini\config\skills\antigravity-quota-guard"
  ```
- **macOS / Linux**:
  ```bash
  cp -r skills/antigravity-quota-guard ~/.gemini/config/skills/antigravity-quota-guard
  ```

---

## Testes Automatizados

Toda a suite de testes (core, historico, estimador, servidor HTTP do HUD, protocolo MCP JSON-RPC 2.0 e higiene de manifestos) roda sem dependencias externas:

```bash
python -m unittest discover -s tests -v
```

O GitHub Actions executa a validacao completa automaticamente em **Ubuntu, Windows e macOS**.

---

## Estrutura do Repositorio

```text
antigravity-quota-guard/
├── .github/workflows/validate.yml
├── plugin/                                # Plugin nativo pronto para o Antigravity
│   ├── plugin.json
│   ├── mcp_config.json
│   ├── assets/logo.svg
│   ├── bin/mcp_server.py                  # Servidor MCP stdio em Python puro
│   ├── rules/AGENTS.md
│   ├── skills/antigravity-quota-guard/
│   └── ui/hud.html                        # MCP App autocontido (SDK oficial)
├── skills/
│   └── antigravity-quota-guard/
│       ├── SKILL.md                       # Agent Skill validada
│       └── scripts/
│           ├── check_quota.py             # Core engine, CLI, historico e estimador
│           └── quota_dashboard.py         # Servidor HUD Web standalone
├── tests/
│   └── test_quota_guard.py                # Testes unitarios + HTTP + MCP
├── CONTRIBUTING.md
├── LICENSE
├── README.md
└── README.pt-BR.md
```

---

## Outros Repositorios Open-Source de Erick Nascimento

- [ops-agent-skills](https://github.com/ericknas85/ops-agent-skills) - 6 Agent Skills para Operacoes, RevOps, Arquitetura de Processos, ROI, SOPs e LGPD.
- [whatsapp-ai-ops-skills](https://github.com/ericknas85/whatsapp-ai-ops-skills) - 6 Agent Skills de producao para Operacoes de WhatsApp com IA (fluxos stateful, anti-ban, anti-alucinacao, LGPD, reducao de no-show e TCO).
- [shopify-ai-ops-skills](https://github.com/ericknas85/shopify-ai-ops-skills) - 6 Agent Skills para Operacoes D2C na Shopify com IA (pipeline GraphQL de catalogo, CRO, SEO/GEO, metafields, unit economics e recuperacao WhatsApp).
- [open-youtube-factory](https://github.com/ericknas85/open-youtube-factory) - Pipeline automatizado ponta a ponta para producao de canais no YouTube + Agent Skill.

---

## Licenca

Licenca MIT. Veja [LICENSE](LICENSE) para mais detalhes.
