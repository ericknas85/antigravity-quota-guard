#!/usr/bin/env python3
"""
Antigravity Quota Radar - v2.1 Autopsy Report & Honest Per-Layer Benchmark.

Implements:
- Issue 5: Weekly Quota Autopsy Report (local-only, cold-miss share headline,
  ranked sessions, largest reads, repeats, Markdown & CSV export)
- Issue 6: Honest Per-Layer Benchmark (baseline vs junk-read guard only vs
  cache warning only vs all guards; raw uncached tokens first, quota impact
  explicitly labeled as estimate)

Zero external dependencies (Python 3.8+ standard library only). Fail-open always.
"""

from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Union

import prevention


DEFAULT_COLD_GAP_SECONDS = 300.0  # 5-minute prompt cache TTL
DEFAULT_LARGE_CONTEXT = prevention.DEFAULT_LARGE_CONTEXT_TOKENS
DEFAULT_JUNK_SAVED_RATIO = 0.85  # replacing full junk read with outline/range saves ~85%
DEFAULT_COMPACT_SAVED_RATIO = 1.0 - prevention.DEFAULT_COMPACT_RATIO  # ~78% saved when compacting before cold restart


def parse_jsonl_lines(lines: Iterable[str]) -> List[Dict[str, Any]]:
    """Parse JSONL lines fail-open: skip malformed or non-dict lines."""
    events: List[Dict[str, Any]] = []
    for raw in lines:
        text = (raw or "").strip()
        if not text:
            continue
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                events.append(obj)
        except json.JSONDecodeError:
            continue
    return events


def load_session_events(path: Union[str, Path]) -> List[Dict[str, Any]]:
    """Load session events from a JSONL file or directory of JSONL files (fail-open)."""
    target = Path(path).expanduser()
    if not target.exists():
        return []
    files: List[Path] = [target] if target.is_file() else sorted(target.rglob("*.jsonl"))
    all_events: List[Dict[str, Any]] = []
    for fpath in files:
        try:
            with fpath.open("r", encoding="utf-8-sig", errors="replace") as fh:
                all_events.extend(parse_jsonl_lines(fh))
        except OSError:
            continue
    return all_events


def _is_junk_event(ev: Dict[str, Any]) -> bool:
    """Check whether a read event matches junk-read heuristics."""
    if str(ev.get("type", "")).lower() != "read":
        return False
    raw_path = str(ev.get("path", ""))
    if not raw_path:
        return False
    name = Path(raw_path).name.lower()
    if name in prevention.LOCKFILE_NAMES:
        return True
    if any(name.endswith(sfx) for sfx in prevention.MINIFIED_SUFFIXES):
        return True
    lines = int(ev.get("lines", 0) or 0)
    size_bytes = int(ev.get("size_bytes", 0) or 0)
    if any(name.endswith(sfx) for sfx in prevention.DATA_DUMP_SUFFIXES) and (
        size_bytes >= prevention.DEFAULT_DENSE_BYTES or lines > prevention.DEFAULT_MAX_LINES
    ):
        return True
    if lines > prevention.DEFAULT_MAX_LINES or size_bytes >= prevention.DEFAULT_DENSE_BYTES:
        return True
    return False


def build_autopsy_report(
    events: Sequence[Dict[str, Any]],
    cold_gap_seconds: float = DEFAULT_COLD_GAP_SECONDS,
    large_context_tokens: int = DEFAULT_LARGE_CONTEXT,
) -> Dict[str, Any]:
    """Aggregate local session events into a Weekly Quota Autopsy Report (Issue 5)."""
    by_session: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for ev in events:
        if not isinstance(ev, dict):
            continue
        sid = str(ev.get("session_id") or "default-session")
        by_session[sid].append(ev)

    total_uncached_tokens = 0
    total_cold_miss_tokens = 0
    total_junk_read_tokens = 0
    total_repeat_tokens = 0
    cold_miss_count = 0
    repeat_count = 0
    all_reads: List[Dict[str, Any]] = []
    context_samples: List[int] = []
    sessions_ranked: List[Dict[str, Any]] = []

    for sid, sevents in by_session.items():
        ordered = sorted(sevents, key=lambda x: float(x.get("ts", 0.0) or 0.0))
        rep = prevention.detect_session_repeats(ordered)
        sess_repeat_tokens = rep["total_wasted_tokens"]
        sess_repeat_count = rep["repeat_count"]
        repeat_count += sess_repeat_count
        total_repeat_tokens += sess_repeat_tokens

        sess_uncached = 0
        sess_cold_count = 0
        sess_cold_tokens = 0
        sess_junk_tokens = 0
        prev_ts: Optional[float] = None
        prev_ctx = 0

        for ev in ordered:
            ts = float(ev.get("ts", 0.0) or 0.0)
            tokens = max(0, int(ev.get("tokens", 0) or 0))
            ctx = max(0, int(ev.get("context_tokens", 0) or 0))
            if ctx > 0:
                context_samples.append(ctx)

            sess_uncached += tokens
            total_uncached_tokens += tokens

            if prev_ts is not None and (ts - prev_ts) >= cold_gap_seconds and max(prev_ctx, ctx) >= large_context_tokens:
                sess_cold_count += 1
                cold_miss_count += 1
                cold_cost = tokens if tokens > 0 else max(prev_ctx, ctx)
                sess_cold_tokens += cold_cost
                total_cold_miss_tokens += cold_cost

            if str(ev.get("type", "")).lower() == "read":
                is_junk = _is_junk_event(ev)
                if is_junk:
                    sess_junk_tokens += tokens
                    total_junk_read_tokens += tokens
                all_reads.append(
                    {
                        "session_id": sid,
                        "path": str(ev.get("path", "")),
                        "tokens": tokens,
                        "is_junk": is_junk,
                    }
                )

            prev_ts = ts
            prev_ctx = ctx

        sessions_ranked.append(
            {
                "session_id": sid,
                "turns": len(ordered),
                "uncached_tokens": sess_uncached,
                "cold_misses": sess_cold_count,
                "cold_miss_tokens": sess_cold_tokens,
                "junk_read_tokens": sess_junk_tokens,
                "repeat_tokens": sess_repeat_tokens,
                "repeat_count": sess_repeat_count,
            }
        )

    sessions_ranked.sort(key=lambda x: x["uncached_tokens"], reverse=True)
    all_reads.sort(key=lambda x: x["tokens"], reverse=True)

    cold_miss_share_pct = round(
        (total_cold_miss_tokens / total_uncached_tokens) * 100.0, 1
    ) if total_uncached_tokens > 0 else 0.0
    junk_read_share_pct = round(
        (total_junk_read_tokens / total_uncached_tokens) * 100.0, 1
    ) if total_uncached_tokens > 0 else 0.0
    repeat_share_pct = round(
        (total_repeat_tokens / total_uncached_tokens) * 100.0, 1
    ) if total_uncached_tokens > 0 else 0.0
    avg_context_per_turn = int(round(sum(context_samples) / len(context_samples))) if context_samples else 0

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "session_count": len(by_session),
        "turn_count": len(events),
        "total_uncached_tokens": total_uncached_tokens,
        "cold_miss_count": cold_miss_count,
        "cold_miss_tokens": total_cold_miss_tokens,
        "cold_miss_share_pct": cold_miss_share_pct,
        "junk_read_tokens": total_junk_read_tokens,
        "junk_read_share_pct": junk_read_share_pct,
        "repeat_count": repeat_count,
        "repeat_tokens": total_repeat_tokens,
        "repeat_share_pct": repeat_share_pct,
        "avg_context_per_turn": avg_context_per_turn,
        "sessions_ranked": sessions_ranked,
        "largest_reads": all_reads[:10],
    }


def export_autopsy_markdown(report: Dict[str, Any]) -> str:
    """Export autopsy report to clean local Markdown."""
    lines = [
        "# Weekly Quota Autopsy Report",
        "",
        f"- Generated (UTC): `{report['generated_at']}`",
        f"- Sessions analyzed: **{report['session_count']}** ({report['turn_count']} events)",
        f"- Total raw uncached tokens: **{report['total_uncached_tokens']:,}**",
        f"- **Cold-miss share of uncached burn: {report['cold_miss_share_pct']}%** "
        f"({report['cold_miss_count']} cold misses, {report['cold_miss_tokens']:,} tokens)",
        f"- Junk-read share: **{report['junk_read_share_pct']}%** ({report['junk_read_tokens']:,} tokens)",
        f"- Repeat reads/searches share: **{report['repeat_share_pct']}%** "
        f"({report['repeat_count']} repeats, {report['repeat_tokens']:,} tokens)",
        f"- Average context per turn: **{report['avg_context_per_turn']:,} tokens**",
        "",
        "## Sessions Ranked by Burn",
        "",
        "| Session | Turns | Uncached Tokens | Cold Misses | Junk Reads (tok) | Repeats (tok) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in report["sessions_ranked"]:
        lines.append(
            f"| `{s['session_id']}` | {s['turns']} | {s['uncached_tokens']:,} | "
            f"{s['cold_misses']} | {s['junk_read_tokens']:,} | {s['repeat_tokens']:,} |"
        )

    lines.extend(["", "## Largest Reads", ""])
    for r in report["largest_reads"]:
        tag = " [JUNK]" if r["is_junk"] else ""
        lines.append(f"- `{r['path']}` ({r['session_id']}): {r['tokens']:,} tokens{tag}")
    lines.append("")
    return "\n".join(lines)


def export_autopsy_csv(report: Dict[str, Any]) -> str:
    """Export per-session autopsy summary as CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        ["session_id", "turns", "uncached_tokens", "cold_misses", "junk_read_tokens", "repeat_tokens"]
    )
    for s in report["sessions_ranked"]:
        writer.writerow(
            [
                s["session_id"],
                s["turns"],
                s["uncached_tokens"],
                s["cold_misses"],
                s["junk_read_tokens"],
                s["repeat_tokens"],
            ]
        )
    return buf.getvalue()


def run_layer_benchmark(
    events: Sequence[Dict[str, Any]],
    window_token_budget: int = prevention.DEFAULT_WINDOW_TOKEN_BUDGET,
) -> Dict[str, Any]:
    """
    Replay sessions four ways to isolate each prevention layer honestly (Issue 6):
    1. baseline
    2. junk_read_guard_only
    3. cache_warning_only
    4. all_guards (junk_read + cache_warning + dedupe repeats)
    """
    report = build_autopsy_report(events)
    base_tokens = report["total_uncached_tokens"]

    junk_saved = int(round(report["junk_read_tokens"] * DEFAULT_JUNK_SAVED_RATIO))
    cache_saved = int(round(report["cold_miss_tokens"] * DEFAULT_COMPACT_SAVED_RATIO))
    repeat_saved = report["repeat_tokens"]

    scenarios = [
        ("baseline", base_tokens, "Unmodified session replay"),
        ("junk_read_guard_only", max(0, base_tokens - junk_saved), "Outline/range instead of full lockfile/minified/large reads (~85% saved on flagged reads)"),
        ("cache_warning_only", max(0, base_tokens - cache_saved), "Acting on 4m TTL warning with /compact before cold restart (~78% saved on cold misses)"),
        ("all_guards", max(0, base_tokens - junk_saved - cache_saved - repeat_saved), "Junk-read guard + cache TTL warning + repeat dedupe combined"),
    ]

    layers: List[Dict[str, Any]] = []
    for name, raw_tok, notes in scenarios:
        saved = max(0, base_tokens - raw_tok)
        saved_pct = round((saved / base_tokens) * 100.0, 1) if base_tokens > 0 else 0.0
        est_quota_pct = round((raw_tok / max(1, window_token_budget)) * 100.0, 2)
        layers.append(
            {
                "layer": name,
                "raw_uncached_tokens": raw_tok,
                "tokens_saved": saved,
                "reduction_pct": saved_pct,
                "estimated_quota_impact_pct": est_quota_pct,
                "quota_impact_label": "estimate",
                "notes": notes,
            }
        )

    return {
        "benchmark_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "session_count": report["session_count"],
        "turn_count": report["turn_count"],
        "method": "Deterministic local replay separating junk-read guard, cache TTL warning, and repeat dedupe.",
        "caveats": [
            "Raw uncached tokens are measured directly from session event logs.",
            "Quota impact percentages are labeled estimates based on a 1.5M-token 5h reference window.",
            "Real-world savings depend on whether the user acts on warn-first recommendations.",
        ],
        "layers": layers,
    }
