#!/usr/bin/env python3
"""
Antigravity Quota Radar - Zero-Dependency MCP Server (JSON-RPC 2.0 over stdio).

Exposes native Antigravity MCP App side-pane HUD (`ui://quota-radar/hud.html`)
plus v2.0-v2.2 tools:
- open_quota_radar
- get_quota_status
- reset_quota_baseline
- estimate_task_tokens
- scan_junk_reads
- check_cache_ttl
- get_quota_autopsy
- run_doctor
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_ROOT / "skills" / "antigravity-quota-radar" / "scripts"
if not SCRIPTS_DIR.is_dir():
    SCRIPTS_DIR = PLUGIN_ROOT.parent / "skills" / "antigravity-quota-radar" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import autopsy  # noqa: E402
import check_quota  # noqa: E402
import doctor  # noqa: E402
import prevention  # noqa: E402

UI_RESOURCE_URI = "ui://quota-radar/hud.html"
UI_HTML_PATH = PLUGIN_ROOT / "ui" / "hud.html"
SERVER_INFO = {"name": "antigravity-quota-radar", "version": "2.0.0"}


def _build_quota_payload(save_baseline: bool = False) -> Dict[str, Any]:
    baseline = None if save_baseline else check_quota.load_snapshot()
    report = check_quota.get_quota_report(
        baseline=baseline,
        record_history=True,
    )
    if save_baseline or baseline is None:
        check_quota.save_snapshot(report)
    return report


TOOLS: List[Dict[str, Any]] = [
    {
        "name": "open_quota_radar",
        "description": "Open the live Antigravity Quota Radar HUD in the side pane (See It, Prevent It, Prove It).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "_meta": {
            "ui": {
                "resourceUri": UI_RESOURCE_URI,
                "visibility": ["model", "app"],
            },
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {
                        "type": "aux_pane",
                        "title": "Quota Radar",
                        "icon": "activity",
                    },
                    {
                        "type": "global",
                        "title": "Quota Radar",
                        "icon": "activity",
                    },
                ]
            },
        },
    },
    {
        "name": "get_quota_status",
        "description": "Fetch live 5-hour and weekly quota limits via official `agy usage --json`, burn rate, ETA, and guardrails.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "save_baseline": {"type": "boolean", "description": "Save current quota as session baseline."}
            },
        },
    },
    {
        "name": "reset_quota_baseline",
        "description": "Reset the session burn-rate baseline snapshot to the current quota.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "estimate_task_tokens",
        "description": "Estimate pre-flight token load for a prompt or path before spawning subagents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Prompt text to estimate."},
                "path": {"type": "string", "description": "Optional file or directory path to estimate."},
                "subagents": {"type": "integer", "default": 1},
                "turns": {"type": "integer", "default": 4},
            },
        },
    },
    {
        "name": "scan_junk_reads",
        "description": "Scan local files or folders for junk reads (lockfiles, minified bundles, logs, >250 lines or >16KB) and suggest cheaper alternatives.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {"type": "array", "items": {"type": "string"}, "description": "Local file or directory paths."},
                "max_lines": {"type": "integer", "default": 250},
                "dense_bytes": {"type": "integer", "default": 16384},
            },
            "required": ["paths"],
        },
    },
    {
        "name": "check_cache_ttl",
        "description": "Evaluate prompt cache TTL state (WARM / EXPIRING at 4m / COLD at 5m+) and compare cold restart vs /compact. Never sends keep-alive pings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "idle_seconds": {"type": "number", "description": "Seconds since last turn."},
                "context_tokens": {"type": "integer", "description": "Estimated active context tokens."},
            },
            "required": ["idle_seconds", "context_tokens"],
        },
    },
    {
        "name": "get_quota_autopsy",
        "description": "Generate local Weekly Quota Autopsy Report and per-layer benchmark from a JSONL session log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sessions_path": {"type": "string", "description": "Path to JSONL session file or folder."}
            },
            "required": ["sessions_path"],
        },
    },
    {
        "name": "run_doctor",
        "description": "Run local installation and environment health checks (Python, agy CLI, plugin, skill, cache).",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def handle_tool_call(name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    args = arguments or {}
    try:
        if name == "open_quota_radar":
            payload = _build_quota_payload(save_baseline=False)
            return {
                "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                "structuredContent": payload,
                "isError": False,
            }
        if name == "get_quota_status":
            payload = _build_quota_payload(save_baseline=bool(args.get("save_baseline", False)))
            return {
                "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                "structuredContent": payload,
                "isError": False,
            }
        if name == "reset_quota_baseline":
            payload = _build_quota_payload(save_baseline=True)
            return {
                "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                "structuredContent": payload,
                "isError": False,
            }
        if name == "estimate_task_tokens":
            text = str(args.get("text", "") or "")
            path = str(args.get("path", "") or "")
            subagents = max(1, int(args.get("subagents", 1) or 1))
            turns = max(1, int(args.get("turns", 4) or 4))
            if path:
                est = check_quota.estimate_path_tokens(path, subagents=subagents, turns=turns)
            else:
                est = check_quota.estimate_text_tokens(text, subagents=subagents, turns=turns)
            return {
                "content": [{"type": "text", "text": json.dumps(est, indent=2)}],
                "structuredContent": est,
                "isError": False,
            }
        if name == "scan_junk_reads":
            paths = args.get("paths") or []
            res = prevention.scan_context_paths(
                paths=paths,
                max_lines=int(args.get("max_lines", prevention.DEFAULT_MAX_LINES)),
                dense_bytes=int(args.get("dense_bytes", prevention.DEFAULT_DENSE_BYTES)),
            )
            return {
                "content": [{"type": "text", "text": json.dumps(res, indent=2)}],
                "structuredContent": res,
                "isError": False,
            }
        if name == "check_cache_ttl":
            now = time.time()
            idle = float(args.get("idle_seconds", 0.0))
            ctx = int(args.get("context_tokens", 0))
            res = prevention.evaluate_cache_state(now - idle, now, ctx)
            return {
                "content": [{"type": "text", "text": json.dumps(res, indent=2)}],
                "structuredContent": res,
                "isError": False,
            }
        if name == "get_quota_autopsy":
            events = autopsy.load_session_events(str(args.get("sessions_path", "")))
            report = autopsy.build_autopsy_report(events)
            bench = autopsy.run_layer_benchmark(events)
            payload = {"autopsy": report, "benchmark": bench}
            return {
                "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                "structuredContent": payload,
                "isError": False,
            }
        if name == "run_doctor":
            res = doctor.run_doctor()
            return {
                "content": [{"type": "text", "text": json.dumps(res, indent=2)}],
                "structuredContent": res,
                "isError": False,
            }
        return {
            "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
            "isError": True,
        }
    except Exception as exc:
        return {
            "content": [{"type": "text", "text": f"Error in {name}: {exc}"}],
            "isError": True,
        }


def handle_request(req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        result = handle_tool_call(str(params.get("name", "")), params.get("arguments"))
        return {"jsonrpc": "2.0", "id": req_id, "result": result}
    if method == "resources/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "resources": [
                    {
                        "uri": UI_RESOURCE_URI,
                        "name": "Antigravity Quota Radar HUD",
                        "description": "Interactive live quota radar side-pane HUD.",
                        "mimeType": "text/html;profile=mcp-app",
                    }
                ]
            },
        }
    if method == "resources/read":
        uri = params.get("uri")
        if uri == UI_RESOURCE_URI and UI_HTML_PATH.is_file():
            html = UI_HTML_PATH.read_text(encoding="utf-8")
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "contents": [
                        {
                            "uri": UI_RESOURCE_URI,
                            "mimeType": "text/html;profile=mcp-app",
                            "text": html,
                        }
                    ]
                },
            }
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32602, "message": f"Unknown resource URI: {uri}"},
        }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


class QuotaMcpServer:
    """Stateful-friendly MCP server facade used by stdio loop and unit tests."""

    def __init__(self, data_dir: Optional[Path] = None) -> None:
        self.data_dir = Path(data_dir) if data_dir else None

    def handle_request(self, req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return handle_request(req)


def main() -> int:
    for line in sys.stdin:
        text = line.strip()
        if not text:
            continue
        try:
            req = json.loads(text)
            resp = handle_request(req)
            if resp is not None:
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()
        except Exception as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
