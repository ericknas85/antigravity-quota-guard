#!/usr/bin/env python3
"""
Antigravity Quota Guard - Core Engine, CLI Checker, Burn-Rate & Token Estimator.

Reads official Antigravity usage limits via `agy usage --json`, converts UTC
reset timestamps into local time + human countdown, applies traffic-light
thresholds, persists a rolling JSONL history for burn-rate / ETA-to-zero
analytics, and estimates pre-flight token load for prompts or workspace paths.

Zero external dependencies (Python 3.8+ standard library only).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


CACHE_DIR = Path.home() / ".cache" / "antigravity-quota-guard"
SNAPSHOT_FILE = CACHE_DIR / "last_snapshot.json"
HISTORY_FILE = CACHE_DIR / "history.jsonl"

THRESHOLD_YELLOW = 35.0
THRESHOLD_RED = 15.0
MAX_HISTORY_ENTRIES = 240
IGNORED_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next"}


def find_agy_binary() -> Optional[str]:
    """Locate the official `agy` CLI binary across Windows, macOS, and Linux."""
    found = shutil.which("agy")
    if found:
        return found

    candidates: List[Path] = []
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            candidates.append(Path(local_app_data) / "agy" / "bin" / "agy.exe")
        candidates.append(Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe")
        candidates.append(Path.home() / ".local" / "bin" / "agy.exe")
    else:
        candidates.extend(
            [
                Path.home() / ".local" / "bin" / "agy",
                Path("/usr/local/bin/agy"),
                Path("/opt/homebrew/bin/agy"),
                Path("/usr/bin/agy"),
            ]
        )

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def fetch_raw_usage(agy_bin: Optional[str] = None, timeout: int = 20) -> Dict[str, Any]:
    """Execute `agy usage --json` and return the parsed JSON payload."""
    binary = agy_bin or find_agy_binary()
    if not binary:
        raise FileNotFoundError(
            "Official `agy` CLI not found in PATH or standard install locations. "
            "Install it from Antigravity settings or run `agy login` first."
        )

    result = subprocess.run(
        [binary, "usage", "--json"],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )

    if result.returncode != 0:
        err_msg = (result.stderr or result.stdout or "Unknown error").strip()
        raise RuntimeError(f"`agy usage --json` failed (exit {result.returncode}): {err_msg}")

    stdout = result.stdout.strip()
    if not stdout:
        raise RuntimeError("`agy usage --json` returned empty output.")

    try:
        return json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON from `agy usage --json`: {exc}") from exc


def parse_iso_utc(value: Optional[str]) -> Optional[datetime]:
    """Parse ISO-8601 UTC timestamp string into an aware datetime."""
    if not value or not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def format_countdown(seconds: Optional[float]) -> str:
    """Format remaining seconds into a concise human-readable countdown."""
    if seconds is None:
        return "n/a"
    if seconds <= 0:
        return "resetting now"
    total = int(seconds)
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours}h {minutes}m"
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def classify_status(remaining_pct: float, disabled: bool) -> str:
    """Return traffic-light status string for a quota bucket."""
    if disabled or remaining_pct <= 0.0:
        return "EXHAUSTED"
    if remaining_pct < THRESHOLD_RED:
        return "RED"
    if remaining_pct < THRESHOLD_YELLOW:
        return "YELLOW"
    return "GREEN"


def normalize_usage(raw: Dict[str, Any], now_utc: Optional[datetime] = None) -> Dict[str, Any]:
    """Normalize raw `agy usage --json` output into a clean structured report."""
    now_utc = now_utc or datetime.now(timezone.utc)
    now_local = now_utc.astimezone()

    command_block = raw.get("command", raw)
    data_block = command_block.get("data", command_block)
    raw_groups = data_block.get("groups", [])

    groups_out: List[Dict[str, Any]] = []
    worst_rank = 0
    status_rank = {"GREEN": 0, "YELLOW": 1, "RED": 2, "EXHAUSTED": 3}

    for group in raw_groups:
        g_name = group.get("name", "Unknown Group")
        g_desc = group.get("description", "")
        buckets_out: List[Dict[str, Any]] = []

        for bucket in group.get("buckets", []):
            disabled = bool(bucket.get("disabled", False))
            frac = bucket.get("remaining_fraction")
            if frac is None:
                remaining_pct = 0.0
            else:
                remaining_pct = round(max(0.0, min(1.0, float(frac))) * 100.0, 1)

            reset_iso = bucket.get("reset_time") or None
            reset_dt_utc = parse_iso_utc(reset_iso)
            reset_local_str: Optional[str] = None
            reset_in_sec: Optional[int] = None

            if reset_dt_utc is not None:
                reset_local = reset_dt_utc.astimezone()
                reset_local_str = reset_local.strftime("%Y-%m-%d %H:%M:%S %Z").strip()
                reset_in_sec = max(0, int((reset_dt_utc - now_utc).total_seconds()))

            status = classify_status(remaining_pct, disabled)
            if not disabled:
                worst_rank = max(worst_rank, status_rank[status])

            window = bucket.get("window") or bucket.get("name") or "unknown"
            bucket_key = f"{g_name}::{window}"

            buckets_out.append(
                {
                    "key": bucket_key,
                    "id": bucket.get("id", bucket_key),
                    "name": bucket.get("name", window),
                    "window": window,
                    "remaining_pct": remaining_pct,
                    "used_pct": round(100.0 - remaining_pct, 1),
                    "disabled": disabled,
                    "status": status,
                    "reset_time_utc": reset_iso,
                    "reset_time_local": reset_local_str,
                    "reset_in_seconds": reset_in_sec,
                    "reset_countdown": format_countdown(reset_in_sec),
                }
            )

        groups_out.append(
            {
                "name": g_name,
                "description": g_desc,
                "buckets": buckets_out,
            }
        )

    rank_to_status = {0: "GREEN", 1: "YELLOW", 2: "RED", 3: "EXHAUSTED"}
    overall_status = rank_to_status[worst_rank]

    recommendations = build_recommendations(groups_out, overall_status)

    return {
        "fetched_at_utc": now_utc.isoformat(),
        "fetched_at_local": now_local.strftime("%Y-%m-%d %H:%M:%S"),
        "timezone": str(now_local.tzinfo or "local"),
        "overall_status": overall_status,
        "groups": groups_out,
        "recommendations": recommendations,
    }


def build_recommendations(groups: List[Dict[str, Any]], overall_status: str) -> List[str]:
    """Generate actionable recommendations based on current quota state."""
    recs: List[str] = []
    for group in groups:
        g_name = group["name"]
        for b in group["buckets"]:
            if b["disabled"]:
                continue
            status = b["status"]
            win = b["window"]
            pct = b["remaining_pct"]
            cd = b["reset_countdown"]
            if status == "EXHAUSTED":
                recs.append(
                    f"{g_name} ({win}) is exhausted (0%). Resets in {cd}. Switch to another model group or wait for reset."
                )
            elif status == "RED":
                recs.append(
                    f"{g_name} ({win}) is critical ({pct:.1f}% left, resets in {cd}). Run /compact, avoid parallel subagents, and keep tasks tightly scoped."
                )
            elif status == "YELLOW":
                recs.append(
                    f"{g_name} ({win}) is in caution zone ({pct:.1f}% left, resets in {cd}). Prefer single-agent flows over wide parallel fan-outs."
                )
    if not recs and overall_status == "GREEN":
        recs.append("All active quota windows are healthy (>= 35% remaining). Safe for normal or parallel workflows.")
    return recs


def extract_flat_buckets(report: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Flatten buckets by key for diffing and history tracking."""
    flat: Dict[str, Dict[str, Any]] = {}
    for g in report.get("groups", []):
        for b in g.get("buckets", []):
            flat[b["key"]] = {
                "group": g["name"],
                "window": b["window"],
                "remaining_pct": b["remaining_pct"],
                "disabled": b["disabled"],
            }
    return flat


def save_snapshot(report: Dict[str, Any], path: Path = SNAPSHOT_FILE) -> Path:
    """Persist current quota report as a baseline snapshot."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "saved_at_utc": report["fetched_at_utc"],
        "saved_at_local": report["fetched_at_local"],
        "buckets": extract_flat_buckets(report),
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def load_snapshot(path: Path = SNAPSHOT_FILE) -> Optional[Dict[str, Any]]:
    """Load saved baseline snapshot if available."""
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def append_history(
    report: Dict[str, Any],
    path: Path = HISTORY_FILE,
    max_entries: int = MAX_HISTORY_ENTRIES,
) -> List[Dict[str, Any]]:
    """Append compact reading to rolling JSONL history and return recent entries."""
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts_utc": report["fetched_at_utc"],
        "ts_local": report["fetched_at_local"],
        "buckets": {
            k: v["remaining_pct"]
            for k, v in extract_flat_buckets(report).items()
            if not v["disabled"]
        },
    }

    entries = load_history(path=path, limit=max_entries)
    entries.append(entry)
    if len(entries) > max_entries:
        entries = entries[-max_entries:]

    lines = [json.dumps(item, ensure_ascii=False) for item in entries]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return entries


def load_history(path: Path = HISTORY_FILE, limit: int = MAX_HISTORY_ENTRIES) -> List[Dict[str, Any]]:
    """Read rolling JSONL quota history."""
    if not path.is_file():
        return []
    items: List[Dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    except OSError:
        return []
    return items[-limit:] if limit > 0 else items


def compute_history_analytics(
    entries: List[Dict[str, Any]],
    current_report: Dict[str, Any],
    sparkline_points: int = 36,
) -> Dict[str, Dict[str, Any]]:
    """Compute sparkline series, burn rate (%/hr), and ETA-to-zero per bucket."""
    analytics: Dict[str, Dict[str, Any]] = {}
    flat = extract_flat_buckets(current_report)

    for key, meta in flat.items():
        if meta["disabled"]:
            continue
        series: List[Dict[str, Any]] = []
        for row in entries:
            val = row.get("buckets", {}).get(key)
            if val is not None:
                series.append({"ts_utc": row.get("ts_utc"), "ts_local": row.get("ts_local"), "pct": float(val)})

        recent = series[-sparkline_points:]
        burn_per_hour: Optional[float] = None
        eta_seconds: Optional[int] = None

        # Calculate burn rate across the recent contiguous downward/flat window (ignore reset jumps > +5%)
        if len(recent) >= 2:
            window_start_idx = 0
            for idx in range(len(recent) - 1, 0, -1):
                if recent[idx]["pct"] - recent[idx - 1]["pct"] > 5.0:
                    window_start_idx = idx
                    break
            segment = recent[window_start_idx:]
            if len(segment) >= 2:
                t0 = parse_iso_utc(segment[0]["ts_utc"])
                t1 = parse_iso_utc(segment[-1]["ts_utc"])
                if t0 and t1:
                    elapsed_hr = (t1 - t0).total_seconds() / 3600.0
                    consumed = segment[0]["pct"] - segment[-1]["pct"]
                    if elapsed_hr >= (10.0 / 3600.0) and consumed > 0.0:
                        burn_per_hour = round(consumed / elapsed_hr, 2)
                        if burn_per_hour > 0.0 and meta["remaining_pct"] > 0.0:
                            eta_seconds = int((meta["remaining_pct"] / burn_per_hour) * 3600.0)

        analytics[key] = {
            "points": [p["pct"] for p in recent],
            "timestamps": [p["ts_local"] for p in recent],
            "sample_count": len(recent),
            "burn_rate_pct_per_hour": burn_per_hour,
            "eta_to_zero_seconds": eta_seconds,
            "eta_to_zero_human": format_countdown(eta_seconds) if eta_seconds is not None else "stable",
        }

    return analytics


def compute_diff(current_report: Dict[str, Any], baseline: Dict[str, Any]) -> Dict[str, Any]:
    """Calculate exact burn rate between baseline snapshot and current report."""
    now_dt = parse_iso_utc(current_report.get("fetched_at_utc"))
    base_dt = parse_iso_utc(baseline.get("saved_at_utc"))
    elapsed_sec: Optional[int] = None
    if now_dt and base_dt:
        elapsed_sec = max(0, int((now_dt - base_dt).total_seconds()))

    current_flat = extract_flat_buckets(current_report)
    base_flat = baseline.get("buckets", {})

    deltas: List[Dict[str, Any]] = []
    for key, cur in current_flat.items():
        if key not in base_flat:
            continue
        prev = base_flat[key]
        delta_pct = round(cur["remaining_pct"] - prev["remaining_pct"], 1)
        consumed_pct = round(max(0.0, -delta_pct), 1)
        est_runs_left: Optional[int] = None
        if consumed_pct > 0.0 and not cur["disabled"]:
            est_runs_left = int(cur["remaining_pct"] // consumed_pct)

        deltas.append(
            {
                "key": key,
                "group": cur["group"],
                "window": cur["window"],
                "before_pct": prev["remaining_pct"],
                "after_pct": cur["remaining_pct"],
                "delta_pct": delta_pct,
                "consumed_pct": consumed_pct,
                "estimated_similar_runs_left": est_runs_left,
            }
        )

    return {
        "baseline_saved_at_local": baseline.get("saved_at_local"),
        "elapsed_seconds": elapsed_sec,
        "elapsed_human": format_countdown(elapsed_sec) if elapsed_sec is not None else "n/a",
        "deltas": deltas,
    }


def estimate_text_tokens(text: str, subagents: int = 1, turns: int = 4) -> Dict[str, Any]:
    """
    Estimate pre-flight prompt + multi-turn agent token footprint.

    Uses standard ~4 chars/token heuristic plus multi-turn context accumulation
    and subagent fan-out multiplier so users can gauge task weight before running.
    """
    chars = len(text)
    words = len(text.split())
    input_tokens = max(1, int(round(chars / 4.0))) if chars > 0 else 0
    safe_subagents = max(1, int(subagents))
    safe_turns = max(1, int(turns))

    # Multi-turn agent loops re-send growing context across tool calls.
    estimated_total_tokens = int(round((input_tokens + 1200) * safe_turns * safe_subagents * 1.35))

    if estimated_total_tokens < 15000:
        tier = "LIGHT"
        advice = "Low footprint. Safe even in YELLOW quota."
    elif estimated_total_tokens < 60000:
        tier = "MODERATE"
        advice = "Standard footprint. Safe in GREEN; monitor in YELLOW."
    elif estimated_total_tokens < 180000:
        tier = "HEAVY"
        advice = "High footprint. Run --save before starting; avoid if quota is RED."
    else:
        tier = "EXTREME"
        advice = "Very heavy fan-out. Split into phases or reduce parallel subagents."

    return {
        "characters": chars,
        "words": words,
        "estimated_input_tokens": input_tokens,
        "subagents": safe_subagents,
        "assumed_turns": safe_turns,
        "estimated_total_tokens": estimated_total_tokens,
        "weight_tier": tier,
        "advice": advice,
    }


def estimate_path_tokens(target_path: str, subagents: int = 1, turns: int = 4) -> Dict[str, Any]:
    """Estimate token weight for a single file or directory of text/code files."""
    p = Path(target_path).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(f"Path not found: {target_path}")

    files_scanned = 0
    total_chars = 0
    total_words = 0

    if p.is_file():
        files_to_scan = [p]
    else:
        files_to_scan = []
        for root, dirs, files in os.walk(p):
            dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]
            for name in files:
                files_to_scan.append(Path(root) / name)

    for fp in files_to_scan:
        try:
            if fp.stat().st_size > 1_000_000:
                continue
            content = fp.read_text(encoding="utf-8", errors="ignore")
            files_scanned += 1
            total_chars += len(content)
            total_words += len(content.split())
        except OSError:
            continue

    est = estimate_text_tokens("x" * total_chars, subagents=subagents, turns=turns)
    est["words"] = total_words
    est["path"] = str(p)
    est["files_scanned"] = files_scanned
    return est


def get_quota_report(
    agy_bin: Optional[str] = None,
    baseline: Optional[Dict[str, Any]] = None,
    record_history: bool = True,
    history_path: Path = HISTORY_FILE,
) -> Dict[str, Any]:
    """High-level helper used by CLI, local HUD dashboard, and MCP server."""
    raw = fetch_raw_usage(agy_bin=agy_bin)
    report = normalize_usage(raw)
    if baseline is not None:
        report["diff"] = compute_diff(report, baseline)
    entries = append_history(report, path=history_path) if record_history else load_history(path=history_path)
    report["analytics"] = compute_history_analytics(entries, report)
    return report


def render_bar(pct: float, width: int = 16) -> str:
    """Render an ASCII progress bar safe for Windows PowerShell and POSIX terminals."""
    filled = int(round((max(0.0, min(100.0, pct)) / 100.0) * width))
    return "[" + ("#" * filled) + ("-" * (width - filled)) + "]"


def print_human_report(report: Dict[str, Any]) -> None:
    """Print clean formatted quota report to stdout."""
    print(f"Antigravity Quota Guard | {report['fetched_at_local']} ({report['timezone']})")
    print(f"Overall Status: {report['overall_status']}")
    print("-" * 82)

    analytics = report.get("analytics", {})

    for group in report["groups"]:
        print(f"\n{group['name']}")
        for b in group["buckets"]:
            if b["disabled"]:
                print(f"  {b['window']:<8} | DISABLED (weekly limit reached)")
                continue
            bar = render_bar(b["remaining_pct"])
            reset_info = b["reset_time_local"] or "n/a"
            extra = ""
            b_stats = analytics.get(b["key"], {})
            if b_stats.get("burn_rate_pct_per_hour"):
                extra = f" | burn {b_stats['burn_rate_pct_per_hour']}%/h (ETA 0%: {b_stats['eta_to_zero_human']})"
            print(
                f"  {b['window']:<8} | {bar} {b['remaining_pct']:5.1f}% | "
                f"{b['status']:<9} | resets in {b['reset_countdown']} ({reset_info}){extra}"
            )

    if "diff" in report and report["diff"]:
        diff = report["diff"]
        print("\n" + "-" * 82)
        print(
            f"Session Burn Rate (vs snapshot at {diff['baseline_saved_at_local']}, "
            f"elapsed: {diff['elapsed_human']})"
        )
        any_change = False
        for d in diff["deltas"]:
            if d["delta_pct"] != 0.0:
                any_change = True
                runs_txt = (
                    f" | ~{d['estimated_similar_runs_left']} similar runs left"
                    if d["estimated_similar_runs_left"] is not None
                    else ""
                )
                sign = "+" if d["delta_pct"] > 0 else ""
                print(
                    f"  {d['group']} ({d['window']}): "
                    f"{d['before_pct']:.1f}% -> {d['after_pct']:.1f}% "
                    f"({sign}{d['delta_pct']:.1f}%){runs_txt}"
                )
        if not any_change:
            print("  No measurable quota change since baseline snapshot.")

    print("\n" + "-" * 82)
    print("Recommendations:")
    for rec in report["recommendations"]:
        print(f"  - {rec}")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check Antigravity quota via official `agy usage --json` with burn-rate tracking and token estimation."
    )
    parser.add_argument("--json", action="store_true", help="Output structured JSON.")
    parser.add_argument("--save", action="store_true", help="Save current reading as baseline snapshot.")
    parser.add_argument("--diff", action="store_true", help="Compare against last --save baseline.")
    parser.add_argument("--no-history", action="store_true", help="Skip appending to rolling history.jsonl.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return exit code 2 on RED or 3 on EXHAUSTED (useful for CI/hooks).",
    )
    parser.add_argument(
        "--estimate",
        default=None,
        help="Estimate token footprint for a file or directory path before running an agent task.",
    )
    parser.add_argument(
        "--estimate-text",
        default=None,
        help="Estimate token footprint for a raw prompt string.",
    )
    parser.add_argument("--subagents", type=int, default=1, help="Subagent count for --estimate (default: 1).")
    parser.add_argument("--turns", type=int, default=4, help="Expected agent turns for --estimate (default: 4).")
    parser.add_argument("--agy-bin", default=None, help="Optional explicit path to the `agy` binary.")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)

    if args.estimate or args.estimate_text is not None:
        try:
            est = (
                estimate_path_tokens(args.estimate, subagents=args.subagents, turns=args.turns)
                if args.estimate
                else estimate_text_tokens(args.estimate_text, subagents=args.subagents, turns=args.turns)
            )
        except Exception as exc:
            if args.json:
                print(json.dumps({"error": str(exc)}, indent=2))
            else:
                print(f"[ERROR] {exc}", file=sys.stderr)
            return 1

        if args.json:
            print(json.dumps(est, indent=2, ensure_ascii=False))
        else:
            print(f"Pre-Flight Token Estimate | Tier: {est['weight_tier']}")
            print(f"  Input tokens (approx): {est['estimated_input_tokens']:,}")
            print(f"  Projected multi-turn total ({est['subagents']} agent x {est['assumed_turns']} turns): {est['estimated_total_tokens']:,} tokens")
            if "files_scanned" in est:
                print(f"  Files scanned: {est['files_scanned']} ({est['path']})")
            print(f"  Advice: {est['advice']}")
        return 0

    baseline = load_snapshot() if args.diff else None

    try:
        report = get_quota_report(
            agy_bin=args.agy_bin,
            baseline=baseline,
            record_history=not args.no_history,
        )
    except Exception as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}, indent=2))
        else:
            print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    if args.diff and baseline is None:
        report["diff_warning"] = (
            f"No baseline snapshot found at {SNAPSHOT_FILE}. Run with --save first."
        )

    if args.save:
        saved_path = save_snapshot(report)
        report["snapshot_saved_to"] = str(saved_path)

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_human_report(report)
        if args.diff and baseline is None:
            print(f"\n[INFO] {report['diff_warning']}")
        if args.save:
            print(f"\n[SAVED] Baseline snapshot written to {SNAPSHOT_FILE}")

    if args.strict:
        if report["overall_status"] == "EXHAUSTED":
            return 3
        if report["overall_status"] == "RED":
            return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
