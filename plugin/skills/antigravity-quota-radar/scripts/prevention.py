#!/usr/bin/env python3
"""
Antigravity Quota Radar - v2.0 Prevention Engine (See It, Prevent It).

Implements:
- Issue 1: Junk-Read Guard (lockfiles, minified bundles, logs/dumps, large files)
- Issue 2: Cache TTL & Idle Warning (4m warn / 5m cold restart vs /compact estimate)
- Issue 3: Prefix-Edit Guard (watched rule/skill/config files mid-session)
- Issue 4: Dedupe & Repeat-Search Detector (contained re-reads & repeated queries)

Design rules:
- Zero external dependencies (Python 3.8+ standard library only).
- Fail-open always: never raises unhandled exceptions to block user work.
- Warn first, block never by default.
- Zero background keep-alive pings or fake requests.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


DEFAULT_IGNORED_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    ".next",
    ".cache",
}

LOCKFILE_NAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "cargo.lock",
    "composer.lock",
    "uv.lock",
    "gemfile.lock",
    "pipfile.lock",
    "bun.lockb",
    "bun.lock",
}

MINIFIED_SUFFIXES = (".min.js", ".min.css", ".bundle.js", ".chunk.js", ".js.map", ".css.map")
DATA_DUMP_SUFFIXES = (".log", ".sql", ".csv", ".tsv", ".jsonl", ".ndjson", ".parquet", ".dump")

DEFAULT_WATCHED_FILES = {
    "GEMINI.md",
    "AGENTS.md",
    "CLAUDE.md",
    "SKILL.md",
    "hooks.json",
    "mcp_config.json",
    "plugin.json",
}
DEFAULT_WATCHED_DIRS = {"rules", "skills", ".gemini"}

DEFAULT_MAX_LINES = 250
DEFAULT_DENSE_BYTES = 16 * 1024  # 16 KB
DEFAULT_LARGE_CONTEXT_TOKENS = 80_000
DEFAULT_CACHE_WARN_SECONDS = 240  # 4 minutes
DEFAULT_CACHE_TTL_SECONDS = 300  # 5 minutes
DEFAULT_COMPACT_RATIO = 0.22  # typical compacted context is ~22% of original
DEFAULT_WINDOW_TOKEN_BUDGET = 1_500_000  # conservative 5h budget estimate for pct display


def _safe_file_stats(path: Path) -> Tuple[int, int]:
    """Return (size_bytes, line_count) safely; fail-open to (0, 0)."""
    try:
        size = path.stat().st_size
        if size == 0:
            return 0, 0
        # Cap read for line counting at 512 KB to stay instant
        read_cap = min(size, 512 * 1024)
        with path.open("rb") as fh:
            chunk = fh.read(read_cap)
        lines = chunk.count(b"\n") + (1 if chunk and not chunk.endswith(b"\n") else 0)
        if size > read_cap and lines > 0:
            lines = int(lines * (size / read_cap))
        return size, lines
    except OSError:
        return 0, 0


def _classify_junk_file(
    path: Path,
    size_bytes: int,
    line_count: int,
    max_lines: int,
    dense_bytes: int,
) -> Optional[Dict[str, Any]]:
    """Classify whether a file is a high-burn / junk read candidate."""
    name_lower = path.name.lower()
    reasons: List[str] = []
    alternative = ""
    instruction = ""

    if name_lower in LOCKFILE_NAMES:
        reasons.append("lockfile")
        alternative = "Skip lockfile; inspect package manifest (package.json / pyproject.toml) instead."
        instruction = f"Do not read `{path.name}` in full; inspect the manifest file instead."
    elif any(name_lower.endswith(sfx) for sfx in MINIFIED_SUFFIXES):
        reasons.append("minified_bundle")
        alternative = "Skip minified/bundle output; read the unminified source file instead."
        instruction = f"Skip `{path.name}` (minified bundle); locate and read the original source file."
    elif any(name_lower.endswith(sfx) for sfx in DATA_DUMP_SUFFIXES) and (
        size_bytes >= dense_bytes or line_count > max_lines
    ):
        reasons.append("log_or_data_dump")
        alternative = "Inspect head/tail or grep for error/header lines only."
        instruction = f"Read only the first 40 lines or matching error lines of `{path.name}`."
    else:
        if line_count > max_lines:
            reasons.append(f"large_file ({line_count} lines > {max_lines})")
        if size_bytes >= dense_bytes:
            reasons.append(f"dense_file ({size_bytes // 1024} KB >= {dense_bytes // 1024} KB)")
        if reasons:
            suggested_end = min(120, max_lines)
            alternative = f"Request outline/symbols first, or read lines 1-{suggested_end} only."
            instruction = (
                f"Search for the target symbol in `{path.name}` first, "
                f"or read lines 1 to {suggested_end} only."
            )

    if not reasons:
        return None

    est_tokens = max(1, int(round(size_bytes / 4.0)))
    return {
        "path": str(path),
        "name": path.name,
        "size_bytes": size_bytes,
        "lines": line_count,
        "estimated_tokens": est_tokens,
        "reasons": reasons,
        "alternative": alternative,
        "copy_instruction": instruction,
    }


def scan_context_paths(
    paths: Sequence[str],
    max_lines: int = DEFAULT_MAX_LINES,
    dense_bytes: int = DEFAULT_DENSE_BYTES,
    max_files: int = 1000,
) -> Dict[str, Any]:
    """
    Scan files or directories for junk-read candidates (Issue 1).
    No file content ever leaves the machine. Fail-open on unreadable paths.
    """
    flagged: List[Dict[str, Any]] = []
    scanned_count = 0
    total_estimated_tokens = 0
    flagged_tokens = 0

    for raw in paths:
        try:
            target = Path(raw).expanduser()
            if not target.exists():
                continue
            candidates: List[Path] = []
            if target.is_file():
                candidates.append(target)
            else:
                for root, dirs, files in os.walk(target):
                    dirs[:] = [d for d in dirs if d not in DEFAULT_IGNORED_DIRS]
                    for fname in files:
                        candidates.append(Path(root) / fname)
                        if len(candidates) >= max_files:
                            break
                    if len(candidates) >= max_files:
                        break

            for fpath in candidates:
                size_bytes, line_count = _safe_file_stats(fpath)
                scanned_count += 1
                tokens = max(0, int(round(size_bytes / 4.0)))
                total_estimated_tokens += tokens
                item = _classify_junk_file(fpath, size_bytes, line_count, max_lines, dense_bytes)
                if item:
                    flagged.append(item)
                    flagged_tokens += item["estimated_tokens"]
        except OSError:
            continue

    flagged.sort(key=lambda x: x["estimated_tokens"], reverse=True)
    return {
        "scanned_files": scanned_count,
        "flagged_count": len(flagged),
        "total_estimated_tokens": total_estimated_tokens,
        "flagged_tokens": flagged_tokens,
        "thresholds": {"max_lines": max_lines, "dense_bytes": dense_bytes},
        "flagged": flagged,
    }


def evaluate_cache_state(
    last_turn_ts: float,
    now_ts: float,
    context_tokens: int,
    large_context_threshold: int = DEFAULT_LARGE_CONTEXT_TOKENS,
    warn_idle_seconds: int = DEFAULT_CACHE_WARN_SECONDS,
    ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS,
    window_token_budget: int = DEFAULT_WINDOW_TOKEN_BUDGET,
) -> Dict[str, Any]:
    """
    Evaluate prompt cache TTL state for the active session (Issue 2).
    Never sends keep-alive pings or background requests.
    """
    idle_seconds = max(0.0, float(now_ts) - float(last_turn_ts))
    ctx = max(0, int(context_tokens))
    large_ctx = ctx >= large_context_threshold

    if idle_seconds >= ttl_seconds:
        state = "COLD"
    elif idle_seconds >= warn_idle_seconds:
        state = "EXPIRING"
    else:
        state = "WARM"

    should_warn = large_ctx and state in ("EXPIRING", "COLD")
    cold_restart_tokens = ctx
    compact_first_tokens = int(round(ctx * DEFAULT_COMPACT_RATIO))
    savings_if_compact = max(0, cold_restart_tokens - compact_first_tokens)
    estimated_quota_pct = round((cold_restart_tokens / max(1, window_token_budget)) * 100.0, 2)
    seconds_until_cold = max(0, int(round(ttl_seconds - idle_seconds)))

    if state == "EXPIRING" and should_warn:
        message = (
            f"Cache TTL (~{ttl_seconds // 60}m) expires in {seconds_until_cold}s. "
            f"Cold restart: ~{cold_restart_tokens:,} tok (~{estimated_quota_pct}% est. window) "
            f"vs /compact first: ~{compact_first_tokens:,} tok."
        )
    elif state == "COLD" and should_warn:
        message = (
            f"Prompt cache is likely COLD ({int(idle_seconds // 60)}m idle). "
            f"Next turn cold restart: ~{cold_restart_tokens:,} tok (~{estimated_quota_pct}% est. window). "
            f"Consider /compact first (~{compact_first_tokens:,} tok)."
        )
    else:
        message = "Cache warm or context below large-session threshold."

    return {
        "state": state,
        "idle_seconds": round(idle_seconds, 1),
        "seconds_until_cold": seconds_until_cold,
        "context_tokens": ctx,
        "large_context": large_ctx,
        "should_warn": should_warn,
        "cold_restart_tokens": cold_restart_tokens,
        "compact_first_tokens": compact_first_tokens,
        "savings_if_compact": savings_if_compact,
        "estimated_quota_pct": estimated_quota_pct,
        "estimated_quota_label": "estimate",
        "message": message,
        "thresholds": {
            "large_context_tokens": large_context_threshold,
            "warn_idle_seconds": warn_idle_seconds,
            "ttl_seconds": ttl_seconds,
        },
    }


def _file_fingerprint(path: Path) -> str:
    """Compute a lightweight SHA-256 fingerprint of a rule/config file."""
    try:
        data = path.read_bytes()
        return hashlib.sha256(data).hexdigest()[:16]
    except OSError:
        return ""


def _iter_watched_files(
    workspace_dir: Path,
    watched_names: Iterable[str] = DEFAULT_WATCHED_FILES,
    watched_dirs: Iterable[str] = DEFAULT_WATCHED_DIRS,
) -> List[Path]:
    """Find watched rule/skill/config files in a workspace safely."""
    names_set = set(watched_names)
    dirs_set = set(watched_dirs)
    found: List[Path] = []
    if not workspace_dir.exists():
        return found

    try:
        for root, dirs, files in os.walk(workspace_dir):
            dirs[:] = [d for d in dirs if d not in DEFAULT_IGNORED_DIRS]
            rel_parts = set(Path(root).relative_to(workspace_dir).parts)
            in_watched_dir = bool(rel_parts & dirs_set)
            for fname in files:
                if fname in names_set or (in_watched_dir and fname.endswith((".md", ".json"))):
                    found.append(Path(root) / fname)
    except OSError:
        return found
    return sorted(set(found))


def snapshot_watched_files(
    workspace_path: str,
    watched_names: Iterable[str] = DEFAULT_WATCHED_FILES,
    watched_dirs: Iterable[str] = DEFAULT_WATCHED_DIRS,
) -> Dict[str, str]:
    """Capture baseline fingerprints for watched prefix/rule files."""
    root = Path(workspace_path).expanduser()
    snap: Dict[str, str] = {}
    for fpath in _iter_watched_files(root, watched_names, watched_dirs):
        snap[str(fpath)] = _file_fingerprint(fpath)
    return snap


def detect_prefix_edits(
    workspace_path: str,
    baseline_snapshot: Dict[str, str],
    context_tokens: int,
    large_context_threshold: int = DEFAULT_LARGE_CONTEXT_TOKENS,
    watched_names: Iterable[str] = DEFAULT_WATCHED_FILES,
    watched_dirs: Iterable[str] = DEFAULT_WATCHED_DIRS,
) -> Dict[str, Any]:
    """
    Detect mid-session edits to cached prefix files (Issue 3).
    Warn only, never blocks edits.
    """
    current = snapshot_watched_files(workspace_path, watched_names, watched_dirs)
    changed: List[str] = []
    for path_str, digest in current.items():
        if path_str not in baseline_snapshot or baseline_snapshot[path_str] != digest:
            changed.append(path_str)
    for path_str in baseline_snapshot:
        if path_str not in current:
            changed.append(path_str)

    ctx = max(0, int(context_tokens))
    large_ctx = ctx >= large_context_threshold
    should_warn = bool(changed) and large_ctx
    rebuild_tokens = ctx if changed else 0

    if should_warn:
        message = (
            f"{len(changed)} watched prefix/rule file(s) changed mid-session with ~{ctx:,} tok context. "
            f"Estimated cache rebuild: ~{rebuild_tokens:,} tok. "
            f"Consider batching rule edits for the next session or running /compact first."
        )
    elif changed:
        message = f"{len(changed)} watched file(s) changed, but context is below threshold ({large_context_threshold:,} tok)."
    else:
        message = "No mid-session prefix/rule edits detected."

    return {
        "should_warn": should_warn,
        "blocked": False,  # Design rule: never block by default
        "changed_files": sorted(changed),
        "context_tokens": ctx,
        "estimated_rebuild_tokens": rebuild_tokens,
        "message": message,
        "current_snapshot": current,
    }


def _normalize_range(start: Optional[int], end: Optional[int]) -> Tuple[int, int]:
    """Normalize line ranges; missing bounds represent full file (0, 10^9)."""
    s = 1 if start is None else max(1, int(start))
    e = 10**9 if end is None else max(s, int(end))
    return s, e


def detect_session_repeats(
    events: Sequence[Dict[str, Any]],
    search_window_seconds: float = 600.0,
) -> Dict[str, Any]:
    """
    Detect identical/contained re-reads and repeated searches in a session (Issue 4).
    Resets state on `compact` or `new_session` events. Read-only, fail-open.
    """
    seen_reads: Dict[str, List[Tuple[int, int]]] = {}
    seen_searches: Dict[str, float] = {}
    repeat_reads: List[Dict[str, Any]] = []
    repeat_searches: List[Dict[str, Any]] = []
    wasted_tokens = 0

    for ev in events:
        if not isinstance(ev, dict):
            continue
        etype = str(ev.get("type", "")).lower()
        ts = float(ev.get("ts", 0.0) or 0.0)
        tokens = max(0, int(ev.get("tokens", 0) or 0))

        if etype in ("compact", "new_session"):
            seen_reads.clear()
            seen_searches.clear()
            continue

        if etype == "read":
            path = str(ev.get("path", "")).strip()
            if not path:
                continue
            start, end = _normalize_range(ev.get("start_line"), ev.get("end_line"))
            prev_ranges = seen_reads.setdefault(path, [])
            is_contained = any(ps <= start and pe >= end for ps, pe in prev_ranges)
            if is_contained:
                repeat_reads.append(
                    {
                        "path": path,
                        "start_line": start,
                        "end_line": None if end == 10**9 else end,
                        "tokens": tokens,
                        "ts": ts,
                    }
                )
                wasted_tokens += tokens
            else:
                prev_ranges.append((start, end))

        elif etype == "search":
            query = str(ev.get("query", "")).strip().lower()
            if not query:
                continue
            prev_ts = seen_searches.get(query)
            if prev_ts is not None and (ts - prev_ts) <= search_window_seconds:
                repeat_searches.append(
                    {
                        "query": ev.get("query", ""),
                        "tokens": tokens,
                        "ts": ts,
                        "seconds_since_last": round(ts - prev_ts, 1),
                    }
                )
                wasted_tokens += tokens
            seen_searches[query] = ts

    return {
        "repeat_reads": repeat_reads,
        "repeat_searches": repeat_searches,
        "repeat_count": len(repeat_reads) + len(repeat_searches),
        "total_wasted_tokens": wasted_tokens,
    }
