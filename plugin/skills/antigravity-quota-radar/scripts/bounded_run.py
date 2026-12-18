#!/usr/bin/env python3
"""
Antigravity Quota Radar - Opt-in Bounded Command Output Helper (Issue 10).

Runs a command without wrapping anything automatically. Preserves the exact
exit code, keeps head + tail + error lines in stdout, and saves the full raw
output locally so context windows are never flooded by build/test logs.

Usage:
  python bounded_run.py -- pytest -q
  python bounded_run.py --head 25 --tail 25 -- npm run build
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


DEFAULT_LOG_DIR = Path.home() / ".cache" / "antigravity-quota-radar" / "command_logs"
ERROR_PATTERN = re.compile(r"\b(error|fail|failed|exception|traceback|fatal|panic)\b", re.IGNORECASE)


def run_bounded(
    command: Sequence[str],
    head_lines: int = 20,
    tail_lines: int = 20,
    max_error_lines: int = 30,
    log_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Execute command, persist full log locally, and return bounded output + exact exit code."""
    if not command:
        raise ValueError("No command provided to bounded_run.")

    proc = subprocess.run(
        list(command),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        check=False,
    )
    raw_output = proc.stdout or ""
    all_lines = raw_output.splitlines()
    total_lines = len(all_lines)

    out_dir = Path(log_dir) if log_dir else DEFAULT_LOG_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    log_path = out_dir / f"run_{stamp}_{proc.returncode}.log"
    log_path.write_text(raw_output, encoding="utf-8")

    if total_lines <= head_lines + tail_lines:
        bounded = raw_output.rstrip("\n")
    else:
        head = all_lines[:head_lines]
        tail_start = max(head_lines, total_lines - tail_lines)
        middle = all_lines[head_lines:tail_start]
        tail = all_lines[tail_start:]

        err_lines = [line for line in middle if ERROR_PATTERN.search(line)][:max_error_lines]
        omitted = max(0, len(middle) - len(err_lines))

        parts: List[str] = []
        parts.extend(head)
        parts.append(f"... [{omitted} middle lines omitted; full log saved at {log_path}] ...")
        if err_lines:
            parts.append("--- Matching error/failure lines from middle ---")
            parts.extend(err_lines)
            parts.append("--- End matching error lines ---")
        parts.extend(tail)
        bounded = "\n".join(parts)

    return {
        "command": list(command),
        "exit_code": proc.returncode,
        "total_lines": total_lines,
        "raw_tokens_estimate": max(0, int(round(len(raw_output) / 4.0))),
        "bounded_tokens_estimate": max(0, int(round(len(bounded) / 4.0))),
        "full_log_path": str(log_path),
        "bounded_output": bounded,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Opt-in helper to bound noisy command output while preserving exit code and full local log."
    )
    parser.add_argument("--head", type=int, default=20, help="Lines to keep from start (default: 20).")
    parser.add_argument("--tail", type=int, default=20, help="Lines to keep from end (default: 20).")
    parser.add_argument("cmd", nargs=argparse.REMAINDER, help="Command to run (prefix with --).")
    args = parser.parse_args(argv)

    cmd = list(args.cmd)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        parser.print_help()
        return 2

    res = run_bounded(cmd, head_lines=args.head, tail_lines=args.tail)
    if res["bounded_output"]:
        print(res["bounded_output"])
    print(
        f"[bounded_run] exit={res['exit_code']} | lines={res['total_lines']} | "
        f"tokens={res['raw_tokens_estimate']:,} -> {res['bounded_tokens_estimate']:,} | "
        f"full_log={res['full_log_path']}",
        file=sys.stderr,
    )
    return int(res["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
