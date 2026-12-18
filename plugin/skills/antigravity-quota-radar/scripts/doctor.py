#!/usr/bin/env python3
"""
Antigravity Quota Radar - Environment & Installation Doctor (Issue 8).

Verifies Python version, `agy` CLI availability, live `agy usage --json`,
plugin registration, global skill path, and local cache permissions, printing
actionable plain-language fixes.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import check_quota


def _check(name: str, ok: bool, message: str, fix: str = "") -> Dict[str, Any]:
    return {
        "name": name,
        "status": "OK" if ok else "WARN",
        "ok": ok,
        "message": message,
        "fix": fix,
    }


def run_doctor(
    home_dir: Optional[Path] = None,
    agy_bin: Optional[str] = "AUTO",
    skip_live_usage: bool = False,
) -> Dict[str, Any]:
    """Run all local health checks and return structured actionable report."""
    home = Path(home_dir) if home_dir else Path.home()
    checks: List[Dict[str, Any]] = []

    # 1. Python version
    py_ok = sys.version_info >= (3, 8)
    checks.append(
        _check(
            "python_version",
            py_ok,
            f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "" if py_ok else "Upgrade to Python 3.8 or newer.",
        )
    )

    # 2. agy binary
    resolved_agy = check_quota.find_agy_binary() if agy_bin == "AUTO" else agy_bin
    checks.append(
        _check(
            "agy_cli",
            bool(resolved_agy),
            f"Found at {resolved_agy}" if resolved_agy else "Official `agy` CLI not found in PATH.",
            "" if resolved_agy else "Install the official Antigravity CLI from Settings and run `agy login`.",
        )
    )

    # 3. Live usage check (optional for unit tests)
    if not skip_live_usage:
        if resolved_agy:
            try:
                raw = check_quota.fetch_raw_usage(agy_bin=resolved_agy, timeout=25)
                groups = len(raw.get("groups", []) or [])
                checks.append(
                    _check("agy_usage_live", True, f"`agy usage --json` succeeded ({groups} quota groups).")
                )
            except Exception as exc:
                checks.append(
                    _check(
                        "agy_usage_live",
                        False,
                        f"`agy usage --json` failed: {exc}",
                        "Run `agy login` to refresh authentication, then retry `agy usage --json`.",
                    )
                )
        else:
            checks.append(
                _check(
                    "agy_usage_live",
                    False,
                    "Skipped because `agy` CLI was not found.",
                    "Install `agy` CLI and run `agy login`.",
                )
            )

    # 4. Plugin installed
    plugin_dir = home / ".gemini" / "config" / "plugins" / "antigravity-quota-radar"
    plugin_json = plugin_dir / "plugin.json"
    checks.append(
        _check(
            "plugin_installed",
            plugin_json.is_file(),
            f"Registered at {plugin_dir}" if plugin_json.is_file() else f"Not found at {plugin_dir}",
            "" if plugin_json.is_file() else "Run `./install.ps1` (Windows) or `./install.sh` (macOS/Linux).",
        )
    )

    # 5. Skill installed
    skill_md = home / ".gemini" / "config" / "skills" / "antigravity-quota-radar" / "SKILL.md"
    checks.append(
        _check(
            "skill_installed",
            skill_md.is_file(),
            f"Installed at {skill_md.parent}" if skill_md.is_file() else f"Not found at {skill_md.parent}",
            "" if skill_md.is_file() else "Run `./install.ps1` or copy `skills/antigravity-quota-radar` into `~/.gemini/config/skills/`.",
        )
    )

    # 6. Cache writable
    cache_dir = home / ".cache" / "antigravity-quota-radar"
    cache_ok = False
    cache_msg = ""
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        probe = cache_dir / ".doctor_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        cache_ok = True
        cache_msg = f"Writable at {cache_dir}"
    except OSError as exc:
        cache_msg = f"Not writable ({exc})"

    checks.append(
        _check(
            "cache_writable",
            cache_ok,
            cache_msg,
            "" if cache_ok else f"Ensure write permissions on {cache_dir}.",
        )
    )

    overall_ok = all(c["ok"] for c in checks)
    return {"overall_ok": overall_ok, "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity Quota Radar installation doctor.")
    parser.add_argument("--json", action="store_true", help="Output JSON.")
    args = parser.parse_args()

    report = run_doctor()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("Antigravity Quota Radar - Doctor Check")
        print("=" * 42)
        for c in report["checks"]:
            icon = "[OK]  " if c["ok"] else "[WARN]"
            print(f"{icon} {c['name']}: {c['message']}")
            if not c["ok"] and c["fix"]:
                print(f"       Fix: {c['fix']}")
        print("-" * 42)
        print("Status: ALL CHECKS PASSED" if report["overall_ok"] else "Status: ACTION NEEDED (see fixes above)")
    return 0 if report["overall_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
