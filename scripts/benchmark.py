#!/usr/bin/env python3
"""
Runnable honest per-layer benchmark entrypoint for Antigravity Quota Radar.

Usage:
  python scripts/benchmark.py
  python scripts/benchmark.py --sessions path/to/sessions.jsonl
  python scripts/benchmark.py --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "antigravity-quota-radar" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import autopsy  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run honest per-layer benchmark on local session logs.")
    parser.add_argument(
        "--sessions",
        default=str(REPO_ROOT / "tests" / "fixtures" / "sample_sessions.jsonl"),
        help="Path to JSONL session file or folder (default: bundled sample fixture).",
    )
    parser.add_argument("--json", action="store_true", help="Output raw JSON.")
    args = parser.parse_args()

    events = autopsy.load_session_events(args.sessions)
    result = autopsy.run_layer_benchmark(events)

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    print(f"Antigravity Quota Radar - Honest Per-Layer Benchmark ({result['benchmark_date']})")
    print(f"Sessions: {result['session_count']} | Events: {result['turn_count']}")
    print()
    print("| Layer | Raw Uncached Tokens | Saved vs Baseline | Est. 5h Window Impact (estimate) |")
    print("| :--- | ---: | ---: | ---: |")
    for row in result["layers"]:
        print(
            f"| `{row['layer']}` | {row['raw_uncached_tokens']:,} | "
            f"-{row['tokens_saved']:,} ({row['reduction_pct']}%) | "
            f"{row['estimated_quota_impact_pct']}% (est.) |"
        )
    print()
    print("Caveats:")
    for c in result["caveats"]:
        print(f"- {c}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
