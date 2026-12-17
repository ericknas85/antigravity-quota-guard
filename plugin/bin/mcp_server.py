#!/usr/bin/env python3
"""
Antigravity Quota Guard - Zero-Dependency MCP Server (stdio) + Native MCP App.

Implements Model Context Protocol (JSON-RPC 2.0 over stdio) using only the
Python 3.8+ standard library. Exposes:
  - Tool `open_quota_hud` (with aux_pane + global entrypoints -> ui://quota-guard/hud.html)
  - Tool `get_quota_status` (model + app visible, returns structuredContent + summary text)
  - Tool `reset_quota_baseline` (model + app visible, resets session burn-rate baseline)
  - Tool `estimate_task_tokens` (model + app visible, pre-flight token estimator)
  - Resource `ui://quota-guard/hud.html` (text/html;profile=mcp-app)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

BIN_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = BIN_DIR.parent
UI_HTML_PATH = PLUGIN_ROOT / "ui" / "hud.html"

# Locate shared check_quota.py module (works both inside repo and installed plugin)
CANDIDATE_SCRIPT_DIRS = [
    PLUGIN_ROOT / "skills" / "antigravity-quota-guard" / "scripts",
    PLUGIN_ROOT.parent / "skills" / "antigravity-quota-guard" / "scripts",
    BIN_DIR,
]
for _d in CANDIDATE_SCRIPT_DIRS:
    if (_d / "check_quota.py").is_file():
        sys.path.insert(0, str(_d))
        break

import check_quota  # noqa: E402

APP_URI = "ui://quota-guard/hud.html"
APP_MIME = "text/html;profile=mcp-app"
SERVER_NAME = "antigravity-quota-guard"
SERVER_VERSION = "1.0.0"


class QuotaMcpServer:
    """Stateful MCP server backing both agent tools and the live side-pane HUD."""

    def __init__(self, data_dir: Optional[Path] = None, agy_bin: Optional[str] = None) -> None:
        self.agy_bin = agy_bin
        self.data_dir = data_dir or check_quota.CACHE_DIR
        self.history_path = self.data_dir / "history.jsonl"
        self.baseline: Optional[Dict[str, Any]] = None

    def _get_report(self, reset_baseline: bool = False) -> Dict[str, Any]:
        if reset_baseline:
            self.baseline = None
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
        return report

    def _format_summary_text(self, report: Dict[str, Any]) -> str:
        lines = [
            f"Antigravity Quota Guard ({report['fetched_at_local']} {report['timezone']})",
            f"Overall Status: {report['overall_status']}",
        ]
        for g in report.get("groups", []):
            for b in g.get("buckets", []):
                if b["disabled"]:
                    lines.append(f"- {g['name']} ({b['window']}): DISABLED")
                else:
                    lines.append(
                        f"- {g['name']} ({b['window']}): {b['remaining_pct']:.1f}% [{b['status']}] "
                        f"| resets in {b['reset_countdown']} ({b['reset_time_local'] or 'n/a'})"
                    )
        return "\n".join(lines)

    def _load_ui_html(self) -> str:
        override = os.environ.get("QUOTA_GUARD_APP_HTML")
        target = Path(override) if override else UI_HTML_PATH
        if target.is_file():
            return target.read_text(encoding="utf-8")
        return "<!doctype html><html><body><p>Quota Guard HUD HTML not found.</p></body></html>"

    def list_tools(self) -> Dict[str, Any]:
        return {
            "tools": [
                {
                    "name": "open_quota_hud",
                    "title": "Quota Guard",
                    "description": (
                        "Open the interactive Antigravity Quota Guard live HUD in the side pane "
                        "with 5h/weekly bars, reset countdowns, sparkline history, and token estimator."
                    ),
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "reset_baseline": {
                                "type": "boolean",
                                "description": "Optional. If true, resets the session burn-rate baseline.",
                            }
                        },
                        "additionalProperties": False,
                    },
                    "_meta": {
                        "ui": {"resourceUri": APP_URI},
                        "com.google.antigravity/ui": {
                            "entrypoints": [
                                {"type": "aux_pane", "title": "Quota Guard"},
                                {"type": "global", "title": "Quota Guard"},
                            ]
                        },
                    },
                },
                {
                    "name": "get_quota_status",
                    "title": "Get Quota Status",
                    "description": (
                        "Fetch current Antigravity 5h and weekly quota via official `agy usage --json`, "
                        "including burn-rate diff, sparkline analytics, and ETA to 0%."
                    ),
                    "inputSchema": {
                        "type": "object",
                        "properties": {},
                        "additionalProperties": False,
                    },
                    "_meta": {"ui": {"visibility": ["model", "app"]}},
                },
                {
                    "name": "reset_quota_baseline",
                    "title": "Reset Quota Baseline",
                    "description": "Reset the session burn-rate baseline snapshot to the current quota reading.",
                    "inputSchema": {
                        "type": "object",
                        "properties": {},
                        "additionalProperties": False,
                    },
                    "_meta": {"ui": {"visibility": ["model", "app"]}},
                },
                {
                    "name": "estimate_task_tokens",
                    "title": "Estimate Task Tokens",
                    "description": (
                        "Estimate pre-flight token load and weight tier (LIGHT/MODERATE/HEAVY/EXTREME) "
                        "for a prompt text or workspace path given subagent count and expected turns."
                    ),
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string", "description": "Prompt or brief text to estimate."},
                            "path": {"type": "string", "description": "Optional file or directory path to estimate."},
                            "subagents": {"type": "integer", "minimum": 1, "maximum": 20, "default": 1},
                            "turns": {"type": "integer", "minimum": 1, "maximum": 40, "default": 4},
                        },
                        "additionalProperties": False,
                    },
                    "_meta": {"ui": {"visibility": ["model", "app"]}},
                },
            ]
        }

    def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        args = arguments or {}
        try:
            if name == "open_quota_hud":
                report = self._get_report(reset_baseline=bool(args.get("reset_baseline", False)))
                return {
                    "content": [{"type": "text", "text": self._format_summary_text(report)}],
                    "structuredContent": report,
                }
            if name == "get_quota_status":
                report = self._get_report(reset_baseline=False)
                return {
                    "content": [{"type": "text", "text": self._format_summary_text(report)}],
                    "structuredContent": report,
                }
            if name == "reset_quota_baseline":
                report = self._get_report(reset_baseline=True)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": "Session baseline reset.\n" + self._format_summary_text(report),
                        }
                    ],
                    "structuredContent": report,
                }
            if name == "estimate_task_tokens":
                subagents = int(args.get("subagents", 1) or 1)
                turns = int(args.get("turns", 4) or 4)
                if args.get("path"):
                    est = check_quota.estimate_path_tokens(str(args["path"]), subagents=subagents, turns=turns)
                else:
                    est = check_quota.estimate_text_tokens(str(args.get("text", "")), subagents=subagents, turns=turns)
                summary = (
                    f"Tier: {est['weight_tier']} | Input: ~{est['estimated_input_tokens']:,} tok | "
                    f"Projected total ({est['subagents']}x{est['assumed_turns']}): "
                    f"~{est['estimated_total_tokens']:,} tok. {est['advice']}"
                )
                return {
                    "content": [{"type": "text", "text": summary}],
                    "structuredContent": est,
                }
            return {
                "isError": True,
                "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
            }
        except Exception as exc:
            return {
                "isError": True,
                "content": [{"type": "text", "text": f"Error executing {name}: {exc}"}],
                "structuredContent": {"error": str(exc)},
            }

    def list_resources(self) -> Dict[str, Any]:
        return {
            "resources": [
                {
                    "uri": APP_URI,
                    "name": "Quota Guard HUD",
                    "description": "Live interactive Antigravity Quota Guard HUD for side pane and global sidebar.",
                    "mimeType": APP_MIME,
                }
            ]
        }

    def read_resource(self, uri: str) -> Dict[str, Any]:
        if uri != APP_URI:
            raise KeyError(f"Unknown resource URI: {uri}")
        return {
            "contents": [
                {
                    "uri": APP_URI,
                    "mimeType": APP_MIME,
                    "text": self._load_ui_html(),
                    "_meta": {"ui": {"prefersBorder": False}},
                }
            ]
        }

    def handle_request(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        method = msg.get("method")
        req_id = msg.get("id")
        params = msg.get("params") or {}

        # Notifications have no id and expect no response
        if req_id is None:
            return None

        try:
            if method == "initialize":
                proto = params.get("protocolVersion") or "2025-03-26"
                result = {
                    "protocolVersion": proto,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "serverInfo": {
                        "name": SERVER_NAME,
                        "version": SERVER_VERSION,
                    },
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = self.list_tools()
            elif method == "tools/call":
                result = self.call_tool(params.get("name", ""), params.get("arguments"))
            elif method == "resources/list":
                result = self.list_resources()
            elif method == "resources/read":
                result = self.read_resource(params.get("uri", ""))
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }

            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except KeyError as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32002, "message": str(exc)},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32603, "message": f"Internal error: {exc}"},
            }


def run_stdio(server: QuotaMcpServer) -> int:
    """Serve MCP JSON-RPC 2.0 requests line-by-line over stdin/stdout."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue

        response = server.handle_request(msg)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Antigravity Quota Guard MCP Server (stdio).")
    parser.add_argument("--data-dir", default=None, help="Directory for persistent history.jsonl.")
    parser.add_argument("--agy-bin", default=None, help="Optional explicit path to `agy` binary.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    data_dir = Path(args.data_dir) if args.data_dir else None
    server = QuotaMcpServer(data_dir=data_dir, agy_bin=args.agy_bin)
    return run_stdio(server)


if __name__ == "__main__":
    sys.exit(main())
