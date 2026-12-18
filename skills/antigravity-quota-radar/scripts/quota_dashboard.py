#!/usr/bin/env python3
"""
ANTIGRAVITY QUOTA RADAR - Live Local HUD Dashboard (Pro Edition).

Serves a lightweight, zero-dependency dark-mode HUD web dashboard at
http://127.0.0.1:8787 that polls the official `agy usage --json` CLI,
renders live SVG burn-rate sparklines, computes ETA-to-zero, offers a
pre-flight token estimator, plays optional audio alerts on YELLOW/RED,
and snaps cleanly into a narrow 340px sidebar next to Antigravity.

Zero external dependencies (Python 3.8+ standard library only).
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import check_quota  # noqa: E402
import prevention  # noqa: E402
import autopsy  # noqa: E402


class QuotaState:
    """Thread-safe holder for baseline snapshot and cached latest report."""

    def __init__(
        self,
        agy_bin: Optional[str] = None,
        history_path: Path = check_quota.HISTORY_FILE,
    ) -> None:
        self.agy_bin = agy_bin
        self.history_path = history_path
        self._lock = threading.Lock()
        self.baseline: Optional[Dict[str, Any]] = None
        self.last_report: Optional[Dict[str, Any]] = None
        self.last_error: Optional[str] = None

    def fetch_and_update(self) -> Dict[str, Any]:
        with self._lock:
            try:
                report = check_quota.get_quota_report(
                    agy_bin=self.agy_bin,
                    baseline=self.baseline,
                    record_history=True,
                    history_path=self.history_path,
                )
                if self.baseline is None:
                    self.baseline = {
                        "saved_at_utc": report["fetched_at_utc"],
                        "saved_at_local": report["fetched_at_local"],
                        "buckets": check_quota.extract_flat_buckets(report),
                    }
                    report["diff"] = check_quota.compute_diff(report, self.baseline)
                self.last_report = report
                self.last_error = None
                return report
            except Exception as exc:
                self.last_error = str(exc)
                return {
                    "error": str(exc),
                    "last_report": self.last_report,
                }

    def reset_baseline(self) -> Dict[str, Any]:
        with self._lock:
            self.baseline = None
        return self.fetch_and_update()


DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Antigravity Quota Radar | Live HUD (See It, Prevent It, Prove It)</title>
  <style>
    :root {
      --bg: #0b0e14;
      --surface: #111622;
      --surface-2: #161d2d;
      --border: #1f2a3f;
      --text: #e6edf7;
      --muted: #8b9bb4;
      --cyan: #22d3ee;
      --green: #34d399;
      --yellow: #fbbf24;
      --red: #f87171;
      --gray: #64748b;
      --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      background-color: var(--bg);
      background-image: radial-gradient(rgba(34, 211, 238, 0.08) 1px, transparent 1px);
      background-size: 20px 20px;
      color: var(--text);
      font-family: var(--sans);
      min-height: 100vh;
      padding: 14px;
      display: flex;
      justify-content: center;
    }

    .app {
      width: 100%;
      max-width: 820px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }

    .topbar {
      background: rgba(17, 22, 34, 0.94);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 12px 14px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }

    .brand { display: flex; align-items: center; gap: 10px; }

    .pulse-dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: var(--green);
      box-shadow: 0 0 10px var(--green);
      flex-shrink: 0;
    }
    .pulse-dot.YELLOW { background: var(--yellow); box-shadow: 0 0 10px var(--yellow); }
    .pulse-dot.RED, .pulse-dot.EXHAUSTED {
      background: var(--red);
      box-shadow: 0 0 12px var(--red);
      animation: blink 1.4s infinite;
    }
    @keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }

    .brand-title {
      font-family: var(--mono);
      font-size: 13px;
      font-weight: 700;
      letter-spacing: 0.05em;
      color: var(--cyan);
      text-transform: uppercase;
    }

    .brand-sub {
      font-size: 11px;
      color: var(--muted);
      font-family: var(--mono);
    }

    .controls { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }

    button, select, input, textarea {
      background: var(--surface-2);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 6px 9px;
      font-size: 11px;
      font-family: var(--mono);
    }

    button, select { cursor: pointer; transition: border-color 0.15s, background 0.15s; }
    button:hover, select:hover { border-color: var(--cyan); background: #1b2438; }
    button.primary { border-color: rgba(34, 211, 238, 0.45); color: var(--cyan); }
    button.active { border-color: var(--green); color: var(--green); }

    .status-banner {
      border-radius: 12px;
      padding: 12px 14px;
      border: 1px solid var(--border);
      background: var(--surface);
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .status-banner.GREEN { border-color: rgba(52, 211, 153, 0.35); }
    .status-banner.YELLOW { border-color: rgba(251, 191, 36, 0.45); background: rgba(251, 191, 36, 0.06); }
    .status-banner.RED, .status-banner.EXHAUSTED { border-color: rgba(248, 113, 113, 0.5); background: rgba(248, 113, 113, 0.07); }

    .badge {
      display: inline-flex;
      align-items: center;
      padding: 3px 8px;
      border-radius: 999px;
      font-family: var(--mono);
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.04em;
    }
    .badge.GREEN, .badge.LIGHT { background: rgba(52, 211, 153, 0.15); color: var(--green); }
    .badge.YELLOW, .badge.MODERATE { background: rgba(251, 191, 36, 0.16); color: var(--yellow); }
    .badge.RED, .badge.EXHAUSTED, .badge.HEAVY, .badge.EXTREME { background: rgba(248, 113, 113, 0.18); color: var(--red); }
    .badge.DISABLED { background: rgba(100, 116, 139, 0.2); color: var(--muted); }

    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 12px;
    }

    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }

    .card-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 8px;
    }

    .card-title { font-size: 13px; font-weight: 700; color: var(--text); }

    .bucket {
      display: flex;
      flex-direction: column;
      gap: 6px;
      padding: 10px;
      border-radius: 10px;
      background: var(--surface-2);
      border: 1px solid rgba(255, 255, 255, 0.04);
    }

    .bucket-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .bucket-label { font-family: var(--mono); font-size: 11px; text-transform: uppercase; color: var(--muted); letter-spacing: 0.05em; }
    .bucket-pct { font-family: var(--mono); font-size: 18px; font-weight: 800; }
    .bucket-pct.GREEN { color: var(--green); }
    .bucket-pct.YELLOW { color: var(--yellow); }
    .bucket-pct.RED, .bucket-pct.EXHAUSTED { color: var(--red); }
    .bucket-pct.DISABLED { color: var(--gray); font-size: 12px; }

    .bar-track {
      width: 100%;
      height: 8px;
      background: #0b0e14;
      border-radius: 999px;
      overflow: hidden;
      border: 1px solid var(--border);
    }
    .bar-fill { height: 100%; border-radius: 999px; transition: width 0.5s ease; }
    .bar-fill.GREEN { background: linear-gradient(90deg, #10b981, #34d399); }
    .bar-fill.YELLOW { background: linear-gradient(90deg, #d97706, #fbbf24); }
    .bar-fill.RED, .bar-fill.EXHAUSTED { background: linear-gradient(90deg, #dc2626, #f87171); }
    .bar-fill.DISABLED { background: var(--gray); }

    .spark-wrap {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding-top: 2px;
    }
    .spark-svg { width: 120px; height: 24px; flex-shrink: 0; }
    .eta-pill {
      font-family: var(--mono);
      font-size: 10px;
      color: var(--muted);
      background: rgba(11, 14, 20, 0.7);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 2px 6px;
    }

    .bucket-meta {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 11px;
      font-family: var(--mono);
      color: var(--muted);
      gap: 8px;
      flex-wrap: wrap;
    }
    .countdown { color: var(--cyan); font-weight: 600; }

    .burn-list, .rec-list { display: flex; flex-direction: column; gap: 8px; font-size: 12px; line-height: 1.45; }

    .burn-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--surface-2);
      font-family: var(--mono);
      font-size: 11px;
      flex-wrap: wrap;
    }
    .delta-neg { color: var(--yellow); font-weight: 700; }
    .delta-zero { color: var(--muted); }
    .delta-pos { color: var(--green); font-weight: 700; }

    .rec-item {
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--surface-2);
      border-left: 3px solid var(--cyan);
      color: var(--text);
    }

    .est-grid { display: flex; flex-direction: column; gap: 8px; }
    .est-row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
    .est-textarea { width: 100%; min-height: 62px; resize: vertical; font-family: var(--sans); font-size: 12px; }
    .est-result {
      display: none;
      padding: 10px;
      border-radius: 8px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      font-family: var(--mono);
      font-size: 11px;
      line-height: 1.5;
    }

    .footer {
      text-align: center;
      font-family: var(--mono);
      font-size: 11px;
      color: var(--muted);
      padding: 4px 0 12px;
    }

    .error-box {
      padding: 12px;
      border-radius: 10px;
      border: 1px solid rgba(248, 113, 113, 0.5);
      background: rgba(248, 113, 113, 0.1);
      color: #fecaca;
      font-family: var(--mono);
      font-size: 12px;
      display: none;
    }

    @media (max-width: 420px) {
      body { padding: 8px; }
      .grid { grid-template-columns: 1fr; }
      .brand-title { font-size: 12px; }
    }
  </style>
</head>
<body>
  <div class="app">
    <header class="topbar">
      <div class="brand">
        <span id="overall-dot" class="pulse-dot"></span>
        <div>
          <div class="brand-title">ANTIGRAVITY QUOTA RADAR</div>
          <div id="last-sync" class="brand-sub">Syncing...</div>
        </div>
      </div>
      <div class="controls">
        <select id="poll-interval" title="Auto-refresh interval">
          <option value="15000">15s</option>
          <option value="30000" selected>30s</option>
          <option value="60000">60s</option>
          <option value="120000">120s</option>
        </select>
        <button id="btn-sound" type="button">Audio: OFF</button>
        <button id="btn-lang" type="button">EN</button>
        <button id="btn-reset" type="button">Zerar Base</button>
        <button id="btn-refresh" class="primary" type="button">Atualizar</button>
      </div>
    </header>

    <div id="error-box" class="error-box"></div>

    <section id="status-banner" class="status-banner">
      <div>
        <div id="status-title" style="font-size: 11px; color: var(--muted); font-family: var(--mono);">STATUS GERAL</div>
        <div id="status-summary" style="font-size: 13px; margin-top: 4px;">Carregando `agy usage --json`...</div>
      </div>
      <span id="overall-badge" class="badge GREEN">LOADING</span>
    </section>

    <section id="groups-grid" class="grid"></section>

    <section class="card">
      <div class="card-header">
        <div id="burn-title" class="card-title">Consumo da Sessao (Burn Rate)</div>
        <span id="burn-meta" class="brand-sub">Base: --</span>
      </div>
      <div id="burn-list" class="burn-list"></div>
    </section>

    <section class="card">
      <div class="card-header">
        <div id="est-title" class="card-title">Estimador Pre-Voo de Tokens</div>
        <span class="brand-sub">~4 chars/token</span>
      </div>
      <div class="est-grid">
        <textarea id="est-input" class="est-textarea" placeholder="Cole aqui seu prompt ou especificacao para estimar o peso antes de rodar..."></textarea>
        <div class="est-row">
          <label class="brand-sub" for="est-agents">Subagentes:</label>
          <input id="est-agents" type="number" min="1" max="20" value="1" style="width: 60px;" />
          <label class="brand-sub" for="est-turns">Turnos:</label>
          <input id="est-turns" type="number" min="1" max="40" value="4" style="width: 60px;" />
          <button id="btn-estimate" class="primary" type="button">Estimar Peso</button>
        </div>
        <div id="est-result" class="est-result"></div>
        <div class="est-row" style="margin-top:8px;">
          <input id="scan-path" type="text" placeholder="Pasta ou arquivo local para Junk-Read Guard (ex: ./src)" style="flex:1; min-width:180px;" />
          <button id="btn-scan" type="button">Scan Junk Reads</button>
        </div>
        <div id="scan-result" class="est-result"></div>
      </div>
    </section>

    <section class="card" id="cache-card">
      <div class="card-header">
        <div class="card-title">Cache TTL &amp; Idle Radar (No Keep-Alive)</div>
        <span id="cache-badge" class="badge green">WARM</span>
      </div>
      <div class="est-row" style="margin-bottom:8px;">
        <label class="brand-sub" for="cache-ctx">Contexto (tok):</label>
        <input id="cache-ctx" type="number" min="0" step="10000" value="95000" style="width:92px;" />
        <label class="brand-sub" for="cache-idle">Idle (s):</label>
        <input id="cache-idle" type="number" min="0" step="30" value="250" style="width:72px;" />
        <button id="btn-cache-check" type="button">Check TTL</button>
      </div>
      <div id="cache-msg" class="brand-sub"></div>
    </section>

    <section class="card">
      <div class="card-header">
        <div id="rec-title" class="card-title">Alertas e Guardrails</div>
      </div>
      <div id="rec-list" class="rec-list"></div>
    </section>

    <footer class="footer">
      Powered by official <code>agy usage --json</code> | Zero-dependency Local HUD (127.0.0.1)
    </footer>
  </div>

  <script>
    const I18N = {
      en: {
        overall: "OVERALL STATUS",
        burnTitle: "Session Burn Rate",
        estTitle: "Pre-Flight Token Estimator",
        estBtn: "Estimate Weight",
        estPlaceholder: "Paste a prompt or task brief to estimate token footprint before running...",
        recTitle: "Smart Guardrails",
        refresh: "Refresh",
        reset: "Reset Baseline",
        synced: "Synced",
        resetsIn: "Resets in",
        disabled: "DISABLED (weekly limit reached)",
        noBurn: "No measurable quota consumption since session baseline.",
        runsLeft: "similar runs left",
        baseline: "Baseline",
        stable: "stable",
        etaZero: "ETA 0%",
        summaryGreen: "Healthy quota across active windows. Safe for normal or parallel workflows.",
        summaryYellow: "Caution zone detected. Prefer focused prompts and avoid wide parallel subagents.",
        summaryRed: "Critical quota detected. Run /compact or switch model groups before heavy tasks.",
        summaryExhausted: "At least one model group is exhausted. Switch groups or wait for reset."
      },
      pt: {
        overall: "STATUS GERAL",
        burnTitle: "Consumo da Sessao (Burn Rate)",
        estTitle: "Estimador Pre-Voo de Tokens",
        estBtn: "Estimar Peso",
        estPlaceholder: "Cole aqui seu prompt ou especificacao para estimar o peso antes de rodar...",
        recTitle: "Alertas e Guardrails",
        refresh: "Atualizar",
        reset: "Zerar Base",
        synced: "Atualizado",
        resetsIn: "Renova em",
        disabled: "DESATIVADO (limite semanal atingido)",
        noBurn: "Nenhum consumo mensuravel desde o inicio da sessao.",
        runsLeft: "rodadas similares restantes",
        baseline: "Base",
        stable: "estavel",
        etaZero: "ETA 0%",
        summaryGreen: "Cota saudavel nas janelas ativas. Seguro para tarefas normais ou paralelas.",
        summaryYellow: "Zona de atencao. Prefira fluxos diretos e evite muitos subagentes em paralelo.",
        summaryRed: "Cota critica. Rode /compact ou troque o grupo de modelo antes de tarefas pesadas.",
        summaryExhausted: "Pelo menos um grupo de modelos zerou. Troque o modelo ou aguarde o reset."
      }
    };

    let lang = "pt";
    let soundEnabled = false;
    let lastAlertedStatus = null;
    let latestData = null;
    let pollTimer = null;

    function t(key) { return I18N[lang][key] || key; }

    function playAlertBeep(urgent) {
      if (!soundEnabled) return;
      try {
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.value = urgent ? 880 : 540;
        gain.gain.value = 0.08;
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start();
        osc.stop(ctx.currentTime + (urgent ? 0.25 : 0.14));
      } catch (_) {}
    }

    function fmtCountdown(sec) {
      if (sec === null || sec === undefined) return "n/a";
      if (sec <= 0) return lang === "pt" ? "renovando agora" : "resetting now";
      const d = Math.floor(sec / 86400);
      const h = Math.floor((sec % 86400) / 3600);
      const m = Math.floor((sec % 3600) / 60);
      const s = Math.floor(sec % 60);
      if (d > 0) return `${d}d ${h}h ${m}m`;
      if (h > 0) return `${h}h ${m}m ${s}s`;
      return `${m}m ${s}s`;
    }

    function buildSparklineSvg(points, status) {
      if (!points || points.length < 2) {
        return `<svg class="spark-svg" viewBox="0 0 120 24"><line x1="2" y1="12" x2="118" y2="12" stroke="#1f2a3f" stroke-dasharray="3 3" stroke-width="1.5"/></svg>`;
      }
      const min = Math.min(...points, 0);
      const max = Math.max(...points, 100);
      const span = Math.max(1, max - min);
      const coords = points.map((v, i) => {
        const x = 2 + (i / (points.length - 1)) * 116;
        const y = 21 - ((v - min) / span) * 18;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      }).join(" ");
      const colorMap = { GREEN: "#34d399", YELLOW: "#fbbf24", RED: "#f87171", EXHAUSTED: "#f87171" };
      const stroke = colorMap[status] || "#22d3ee";
      return `<svg class="spark-svg" viewBox="0 0 120 24"><polyline fill="none" stroke="${stroke}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" points="${coords}"/></svg>`;
    }

    function render(data) {
      latestData = data;
      const errBox = document.getElementById("error-box");
      if (data.error) {
        errBox.style.display = "block";
        errBox.textContent = "Error: " + data.error;
        if (!data.last_report) return;
        data = data.last_report;
      } else {
        errBox.style.display = "none";
      }

      const status = data.overall_status || "GREEN";
      if (status !== lastAlertedStatus && (status === "YELLOW" || status === "RED" || status === "EXHAUSTED")) {
        playAlertBeep(status !== "YELLOW");
      }
      lastAlertedStatus = status;

      document.getElementById("overall-dot").className = "pulse-dot " + status;
      const badge = document.getElementById("overall-badge");
      badge.className = "badge " + status;
      badge.textContent = status;
      document.getElementById("status-banner").className = "status-banner " + status;

      document.getElementById("status-title").textContent = t("overall");
      document.getElementById("burn-title").textContent = t("burnTitle");
      document.getElementById("est-title").textContent = t("estTitle");
      document.getElementById("btn-estimate").textContent = t("estBtn");
      document.getElementById("est-input").placeholder = t("estPlaceholder");
      document.getElementById("rec-title").textContent = t("recTitle");
      document.getElementById("btn-refresh").textContent = t("refresh");
      document.getElementById("btn-reset").textContent = t("reset");
      document.getElementById("btn-lang").textContent = lang === "pt" ? "EN" : "PT-BR";

      const summaryMap = {
        GREEN: t("summaryGreen"),
        YELLOW: t("summaryYellow"),
        RED: t("summaryRed"),
        EXHAUSTED: t("summaryExhausted")
      };
      document.getElementById("status-summary").textContent = summaryMap[status] || "";
      document.getElementById("last-sync").textContent = `${t("synced")}: ${data.fetched_at_local}`;

      const analytics = data.analytics || {};
      const grid = document.getElementById("groups-grid");
      grid.innerHTML = "";

      for (const group of data.groups || []) {
        const card = document.createElement("div");
        card.className = "card";
        card.innerHTML = `<div class="card-header"><div class="card-title">${group.name}</div></div>`;

        for (const b of group.buckets || []) {
          const box = document.createElement("div");
          box.className = "bucket";
          const stClass = b.disabled ? "DISABLED" : b.status;
          const pctLabel = b.disabled ? t("disabled") : `${b.remaining_pct.toFixed(1)}%`;
          const barWidth = b.disabled ? 0 : Math.max(0, Math.min(100, b.remaining_pct));
          const stats = analytics[b.key] || {};
          const sparkHtml = b.disabled ? "" : buildSparklineSvg(stats.points || [], b.status);
          const burnText = stats.burn_rate_pct_per_hour
            ? `${stats.burn_rate_pct_per_hour}%/h | ${t("etaZero")}: ${stats.eta_to_zero_human}`
            : `${t("etaZero")}: ${t("stable")}`;

          box.innerHTML = `
            <div class="bucket-top">
              <span class="bucket-label">${b.window}</span>
              <span class="bucket-pct ${stClass}">${pctLabel}</span>
            </div>
            <div class="bar-track">
              <div class="bar-fill ${stClass}" style="width: ${barWidth}%"></div>
            </div>
            ${b.disabled ? "" : `<div class="spark-wrap">${sparkHtml}<span class="eta-pill">${burnText}</span></div>`}
            <div class="bucket-meta">
              <span class="countdown" data-reset-utc="${b.reset_time_utc || ""}">
                ${b.reset_time_utc ? t("resetsIn") + " " + fmtCountdown(b.reset_in_seconds) : "--"}
              </span>
              <span>${b.reset_time_local || ""}</span>
            </div>
          `;
          card.appendChild(box);
        }
        grid.appendChild(card);
      }

      const burnList = document.getElementById("burn-list");
      burnList.innerHTML = "";
      const diff = data.diff;
      if (diff) {
        document.getElementById("burn-meta").textContent = `${t("baseline")}: ${diff.baseline_saved_at_local || "--"}`;
        const changed = (diff.deltas || []).filter(d => d.delta_pct !== 0);
        if (changed.length === 0) {
          burnList.innerHTML = `<div class="burn-row"><span class="delta-zero">${t("noBurn")}</span></div>`;
        } else {
          for (const d of changed) {
            const cls = d.delta_pct < 0 ? "delta-neg" : "delta-pos";
            const sign = d.delta_pct > 0 ? "+" : "";
            const runs = d.estimated_similar_runs_left !== null ? ` (~${d.estimated_similar_runs_left} ${t("runsLeft")})` : "";
            const row = document.createElement("div");
            row.className = "burn-row";
            row.innerHTML = `
              <span>${d.group} (${d.window})</span>
              <span class="${cls}">${d.before_pct.toFixed(1)}% -> ${d.after_pct.toFixed(1)}% (${sign}${d.delta_pct.toFixed(1)}%)${runs}</span>
            `;
            burnList.appendChild(row);
          }
        }
      }

      const recList = document.getElementById("rec-list");
      recList.innerHTML = "";
      for (const rec of data.recommendations || []) {
        const div = document.createElement("div");
        div.className = "rec-item";
        div.textContent = rec;
        recList.appendChild(div);
      }
    }

    function tickCountdowns() {
      const nowMs = Date.now();
      document.querySelectorAll(".countdown[data-reset-utc]").forEach(el => {
        const iso = el.getAttribute("data-reset-utc");
        if (!iso) return;
        const targetMs = Date.parse(iso);
        if (Number.isNaN(targetMs)) return;
        const sec = Math.max(0, Math.floor((targetMs - nowMs) / 1000));
        el.textContent = `${t("resetsIn")} ${fmtCountdown(sec)}`;
      });
    }

    async function fetchQuota() {
      try {
        const res = await fetch("/api/quota", { cache: "no-store" });
        const data = await res.json();
        render(data);
      } catch (err) {
        render({ error: String(err) });
      }
    }

    async function resetBaseline() {
      try {
        const res = await fetch("/api/reset-baseline", { method: "POST" });
        const data = await res.json();
        render(data);
      } catch (err) {
        render({ error: String(err) });
      }
    }

    async function runEstimate() {
      const text = document.getElementById("est-input").value || "";
      const subagents = parseInt(document.getElementById("est-agents").value, 10) || 1;
      const turns = parseInt(document.getElementById("est-turns").value, 10) || 4;
      const box = document.getElementById("est-result");
      try {
        const res = await fetch("/api/estimate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text, subagents, turns })
        });
        const est = await res.json();
        box.style.display = "block";
        box.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <span>Input: <strong>${est.estimated_input_tokens.toLocaleString()}</strong> tok | Total (${est.subagents}x${est.assumed_turns}): <strong>${est.estimated_total_tokens.toLocaleString()}</strong> tok</span>
            <span class="badge ${est.weight_tier}">${est.weight_tier}</span>
          </div>
          <div style="color:var(--muted);">${est.advice}</div>
        `;
      } catch (err) {
        box.style.display = "block";
        box.textContent = "Error: " + String(err);
      }
    }

    function schedulePoll() {
      if (pollTimer) clearInterval(pollTimer);
      const ms = parseInt(document.getElementById("poll-interval").value, 10) || 30000;
      pollTimer = setInterval(fetchQuota, ms);
    }

    async function runJunkScan() {
      const box = document.getElementById("scan-result");
      const target = document.getElementById("scan-path").value.trim();
      if (!target) {
        box.style.display = "none";
        return;
      }
      try {
        const res = await fetch("/api/scan", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ paths: [target] })
        });
        const data = await res.json();
        box.style.display = "block";
        if (!data.flagged || data.flagged.length === 0) {
          box.innerHTML = `<div style="color:var(--green)">0 junk reads flagged across ${data.scanned_files} file(s).</div>`;
          return;
        }
        const rows = data.flagged.slice(0, 6).map((f, idx) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid var(--border);">
            <div>
              <div><strong>${f.name}</strong> (${f.estimated_tokens.toLocaleString()} tok) <span style="color:var(--yellow)">[${f.reasons.join(", ")}]</span></div>
              <div style="color:var(--muted);font-size:11px;">${f.alternative}</div>
            </div>
            <button type="button" onclick="navigator.clipboard && navigator.clipboard.writeText(${JSON.stringify(f.copy_instruction)})">Copy</button>
          </div>`).join("");
        box.innerHTML = `<div style="margin-bottom:6px;color:var(--yellow)"><strong>${data.flagged_count} flagged</strong> (~${data.flagged_tokens.toLocaleString()} tok)</div>${rows}`;
      } catch (err) {
        box.style.display = "block";
        box.textContent = "Scan error: " + String(err);
      }
    }

    async function runCacheCheck() {
      const ctx = parseInt(document.getElementById("cache-ctx").value, 10) || 0;
      const idle = parseFloat(document.getElementById("cache-idle").value) || 0;
      try {
        const res = await fetch("/api/cache-state", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ context_tokens: ctx, idle_seconds: idle })
        });
        const d = await res.json();
        const badge = document.getElementById("cache-badge");
        badge.textContent = d.state;
        badge.className = "badge " + (d.state === "WARM" ? "green" : (d.state === "EXPIRING" ? "yellow" : "red"));
        document.getElementById("cache-msg").textContent = d.message;
      } catch (err) {
        document.getElementById("cache-msg").textContent = "Cache check error: " + String(err);
      }
    }

    document.getElementById("btn-refresh").addEventListener("click", fetchQuota);
    document.getElementById("btn-reset").addEventListener("click", resetBaseline);
    document.getElementById("btn-estimate").addEventListener("click", runEstimate);
    document.getElementById("btn-scan").addEventListener("click", runJunkScan);
    document.getElementById("btn-cache-check").addEventListener("click", runCacheCheck);
    runCacheCheck();
    document.getElementById("poll-interval").addEventListener("change", schedulePoll);
    document.getElementById("btn-lang").addEventListener("click", () => {
      lang = lang === "pt" ? "en" : "pt";
      if (latestData) render(latestData);
    });
    document.getElementById("btn-sound").addEventListener("click", (e) => {
      soundEnabled = !soundEnabled;
      e.target.textContent = soundEnabled ? "Audio: ON" : "Audio: OFF";
      e.target.classList.toggle("active", soundEnabled);
      if (soundEnabled) playAlertBeep(false);
    });

    fetchQuota();
    schedulePoll();
    setInterval(tickCountdowns, 1000);
  </script>
</body>
</html>
"""


def make_handler(state: QuotaState):
    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, payload: Dict[str, Any], code: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, html: str) -> None:
            body = html.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/" or self.path.startswith("/?"):
                self._send_html(DASHBOARD_HTML)
            elif self.path == "/api/quota":
                report = state.fetch_and_update()
                self._send_json(report)
            elif self.path == "/api/history":
                entries = check_quota.load_history(path=state.history_path)
                self._send_json({"entries": entries})
            elif self.path == "/health":
                self._send_json({"status": "ok"})
            else:
                self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

        def do_POST(self) -> None:
            if self.path == "/api/reset-baseline":
                report = state.reset_baseline()
                self._send_json(report)
            elif self.path == "/api/estimate":
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw_body = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    data = json.loads(raw_body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    self._send_json({"error": "Invalid JSON body"}, code=400)
                    return
                est = check_quota.estimate_text_tokens(
                    str(data.get("text", "")),
                    subagents=int(data.get("subagents", 1) or 1),
                    turns=int(data.get("turns", 4) or 4),
                )
                self._send_json(est)
            elif self.path == "/api/scan":
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw_body = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    data = json.loads(raw_body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    self._send_json({"error": "Invalid JSON body"}, code=400)
                    return
                res = prevention.scan_context_paths(data.get("paths") or [])
                self._send_json(res)
            elif self.path == "/api/cache-state":
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw_body = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    data = json.loads(raw_body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    self._send_json({"error": "Invalid JSON body"}, code=400)
                    return
                import time as _time
                now = _time.time()
                idle = float(data.get("idle_seconds", 0.0) or 0.0)
                ctx = int(data.get("context_tokens", 0) or 0)
                res = prevention.evaluate_cache_state(now - idle, now, ctx)
                self._send_json(res)
            elif self.path == "/api/autopsy":
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw_body = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    data = json.loads(raw_body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    self._send_json({"error": "Invalid JSON body"}, code=400)
                    return
                events = autopsy.load_session_events(str(data.get("sessions_path", "")))
                rep = autopsy.build_autopsy_report(events)
                self._send_json(
                    {
                        "report": rep,
                        "benchmark": autopsy.run_layer_benchmark(events),
                        "markdown": autopsy.export_autopsy_markdown(rep),
                        "csv": autopsy.export_autopsy_csv(rep),
                    }
                )
            else:
                self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

        def log_message(self, format: str, *args: Any) -> None:
            return

    return Handler


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Start the local ANTIGRAVITY QUOTA RADAR live HUD dashboard."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8787, help="Bind port (default: 8787).")
    parser.add_argument("--no-open", action="store_true", help="Do not auto-open browser tab.")
    parser.add_argument("--agy-bin", default=None, help="Optional explicit path to `agy` binary.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    state = QuotaState(agy_bin=args.agy_bin)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(state))
    url = f"http://{args.host}:{args.port}"
    print(f"ANTIGRAVITY QUOTA RADAR HUD running at {url}")
    print("Tip: Snap this window beside Antigravity (340px+ sidebar mode supported).")
    print("Press Ctrl+C to stop.")

    if not args.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down ANTIGRAVITY QUOTA RADAR HUD.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
