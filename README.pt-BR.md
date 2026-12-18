# Antigravity Quota Radar

[![License: MIT](https://img.shields.io/badge/License-MIT-22d3ee.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-34d399.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencias-Zero-34d399.svg)](#inicio-rapido)
[![Tests](https://img.shields.io/badge/Testes-17%20passando-34d399.svg)](tests/)
[![MCP App Ready](https://img.shields.io/badge/Plugin_Antigravity-Painel_Lateral_Nativo-22d3ee.svg)](#instalacao-em-um-comando--doctor)
[![CI Matrix](https://img.shields.io/badge/CI-Ubuntu_%7C_Windows_%7C_macOS-34d399.svg)](.github/workflows/validate.yml)

**[Read in English](README.md)**

> **Renomeado de `antigravity-quota-guard` para `antigravity-quota-radar` na v2.0** para evitar colisao de nome com `Yaraill/antigravity-quota-guard` e deixar claro nosso posicionamento de painel de controle (nao mais um pipeline de hooks). Links antigos do GitHub redirecionam automaticamente.

## Ver, prevenir e provar.

O **painel de controle local de cota** para **Google Antigravity** (Plugin nativo no painel lateral MCP App + HUD Web + CLI), construido 100% sobre o comando oficial `agy usage --json` com **zero dependencias externas em Python**.

- **Ver:** janelas de 5 horas e semanais no fuso local, taxa de queima (`%/h`), sparklines SVG, previsao de esgotamento (`ETA 0%`) e estado do TTL de cache.
- **Prevenir:** guard de leitura lixo (lockfiles, bundles minificados, logs e arquivos >250 linhas ou >16 KB) com copia de instrucao em 1 clique, aviso de TTL de cache aos 4 minutos (cold restart vs `/compact`), aviso de edicao de arquivos de regra com contexto grande e detector de releitura/busca repetida. **Avisa primeiro, nunca bloqueia por padrao. Zero pings de keep-alive.**
- **Provar:** relatorio semanal de autopsia local (exportacao em Markdown e CSV) e benchmark honesto reproduzivel separando o efeito de cada camada.

<p align="center">
  <img src="assets/hud-preview.png" alt="Previa ao vivo do Antigravity Quota Radar v2.0 com alerta de Cache TTL" width="760" />
</p>

---

## Benchmark Honesto por Camada (2026-12-18)

Reproduzido localmente sem dependencias via `python scripts/benchmark.py` sobre [tests/fixtures/sample_sessions.jsonl](tests/fixtures/sample_sessions.jsonl) (4 sessoes, 15 eventos). Rode tambem nos seus proprios logs locais com `python scripts/benchmark.py --sessions caminho/para/logs.jsonl`.

| Camada | Tokens Brutos (Uncached) | Economia vs Baseline | Impacto Est. Janela 5h *(estimativa)* |
| :--- | ---: | ---: | ---: |
| `baseline` | 420.600 | -0 (0,0%) | 28,04% *(est.)* |
| `junk_read_guard_only` | 302.620 | -117.980 (28,1%) | 20,17% *(est.)* |
| `cache_warning_only` | 209.220 | -211.380 (50,3%) | 13,95% *(est.)* |
| `all_guards` | 89.140 | -331.460 (78,8%) | 5,94% *(est.)* |

**Ressalvas honestas:**
- Os tokens brutos sem cache sao medidos diretamente do log de eventos das sessoes.
- Os percentuais da janela de 5h sao rotulados como **estimativas** (base de referencia de 1,5M tokens).
- Duas premissas de modelagem entram na conta do benchmark, e as duas são escolhas, não medições: agir sobre um aviso de leitura lixo é modelado como corte de cerca de 85% dos tokens daquela leitura (outline ou intervalo de linhas em vez do arquivo inteiro), e o contexto depois do `/compact` é modelado em cerca de 22% do tamanho anterior à compactação.
- Como o Quota Radar atua no modo **aviso primeiro (sem bloqueio por padrao)**, a economia real depende de agir sobre os alertas (ler por faixa/outline e rodar `/compact` antes de um cold restart).

---

## Principios de Arquitetura

- **Zero dependencias:** apenas Python 3.8+ (stdlib) + HTML/JS puro. Sem `pip install`, sem nuvem, sem telemetria.
- **Fail-open sempre:** qualquer falha em um guard ou parser nunca trava seu trabalho.
- **Aviso primeiro, bloqueio nunca por padrao:** sem wrappers invasivos ou bloqueios forcados.
- **Zero pings de keep-alive:** protecao de cache significa avisar antes do TTL expirar e encolher o cold miss, nunca burlar o servidor com requisicoes falsas.
- **Credito a arte anterior:** limites de leitura, avisos de TTL de cache e autopsia de cota sao ideias conhecidas na comunidade (incluindo `zackruce/antigravity-token-guard` e `Yaraill/antigravity-quota-guard`). Nossa camada foca em **previsao + painel nativo lateral + prova transparente por camada**.

---

## Instalacao em Um Comando + Doctor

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

Os instaladores fazem backup automatico de qualquer configuracao anterior, instalam o plugin nativo + skill global e executam `doctor.py` para checar Python, CLI `agy`, `agy usage --json`, registro do plugin e permissoes de cache. Para desinstalar e restaurar o backup: `.\install.ps1 -Uninstall` ou `./install.sh --uninstall`.

---

## Inicio Rapido (CLI & HUD Web)

```bash
# 1. Checar cota ao vivo + salvar baseline da sessao
python skills/antigravity-quota-radar/scripts/check_quota.py --save

# 2. Abrir o HUD Web v2.0 (See It + Junk-Read Guard + Cache TTL Radar)
python skills/antigravity-quota-radar/scripts/quota_dashboard.py --port 8787

# 3. Rodar o diagnostico doctor
python skills/antigravity-quota-radar/scripts/doctor.py

# 4. Rodar o benchmark honesto por camada
python scripts/benchmark.py

# 5. Helper opt-in de saida limitada (preserva exit code e salva log completo local)
python skills/antigravity-quota-radar/scripts/bounded_run.py -- python -m unittest discover -s tests -v
```

---

## Suite de Testes (Zero Dependencias)

Um unico comando executa todos os **17 testes unitarios e de integracao** cobrindo motor de cota, junk-read guard, transicoes de TTL de cache, prefix-edit guard, detector de repeticoes, exportacao MD/CSV da autopsia semanal, benchmark por camada, bounded runner, doctor, endpoints HTTP do HUD e contratos MCP JSON-RPC 2.0:

```bash
python -m unittest discover -s tests -v
```

## Licenca

Licenca MIT. Veja [LICENSE](LICENSE).
