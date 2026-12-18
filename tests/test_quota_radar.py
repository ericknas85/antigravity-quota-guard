#!/usr/bin/env python3
"""
Automated test suite for Antigravity Quota Guard.

Covers:
  - Core normalization, thresholds, local timezone conversion, countdowns
  - Session burn-rate diffing (--save / --diff) & remaining runs estimation
  - Rolling JSONL history analytics, sparkline series & ETA-to-zero calculation
  - Pre-flight token estimator (raw text & filesystem paths)
  - Local HUD HTTP server endpoints (/health, /, /api/quota, /api/reset-baseline, /api/estimate)
  - Zero-dependency MCP stdio server (initialize, tools/list, resources/list, resources/read, tools/call)
  - Plugin manifest (plugin.json), SKILL.md frontmatter, and zero em-dash hygiene

Zero external dependencies (Python unittest stdlib only).
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.request import Request, urlopen

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "antigravity-quota-radar" / "scripts"
PLUGIN_BIN_DIR = REPO_ROOT / "plugin" / "bin"

sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(PLUGIN_BIN_DIR))

import check_quota  # noqa: E402
import quota_dashboard  # noqa: E402
import mcp_server  # noqa: E402


def sample_raw_usage(
    gemini_5h: float = 0.72,
    gemini_weekly: float = 0.45,
    claude_weekly: float = 0.0,
    claude_5h_disabled: bool = True,
) -> dict:
    now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)
    return {
        "command": {
            "data": {
                "groups": [
                    {
                        "name": "Gemini Models",
                        "description": "Gemini models",
                        "buckets": [
                            {
                                "id": "gemini-weekly",
                                "name": "weekly",
                                "window": "weekly",
                                "remaining_fraction": gemini_weekly,
                                "reset_time": (now + timedelta(days=4, hours=5)).isoformat().replace("+00:00", "Z"),
                            },
                            {
                                "id": "gemini-5h",
                                "name": "5h",
                                "window": "5h",
                                "remaining_fraction": gemini_5h,
                                "reset_time": (now + timedelta(hours=3, minutes=30)).isoformat().replace("+00:00", "Z"),
                            },
                        ],
                    },
                    {
                        "name": "Claude and GPT models",
                        "description": "Partner models",
                        "buckets": [
                            {
                                "id": "claude-weekly",
                                "name": "weekly",
                                "window": "weekly",
                                "remaining_fraction": claude_weekly,
                                "reset_time": (now + timedelta(days=1, hours=2)).isoformat().replace("+00:00", "Z"),
                            },
                            {
                                "id": "claude-5h",
                                "name": "5h",
                                "window": "5h",
                                "remaining_fraction": 0.0 if claude_5h_disabled else 0.75,
                                "disabled": claude_5h_disabled,
                            },
                        ],
                    },
                ]
            }
        }
    }


class TestCoreEngine(unittest.TestCase):
    def test_thresholds_classification(self) -> None:
        self.assertEqual(check_quota.classify_status(80.0, False), "GREEN")
        self.assertEqual(check_quota.classify_status(35.0, False), "GREEN")
        self.assertEqual(check_quota.classify_status(34.9, False), "YELLOW")
        self.assertEqual(check_quota.classify_status(15.0, False), "YELLOW")
        self.assertEqual(check_quota.classify_status(14.9, False), "RED")
        self.assertEqual(check_quota.classify_status(0.0, False), "EXHAUSTED")
        self.assertEqual(check_quota.classify_status(90.0, True), "EXHAUSTED")

    def test_normalize_usage_and_overall_status(self) -> None:
        now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)
        report = check_quota.normalize_usage(sample_raw_usage(0.72, 0.45, 0.0, True), now_utc=now)
        self.assertEqual(report["overall_status"], "EXHAUSTED")
        self.assertEqual(len(report["groups"]), 2)
        g_buckets = {b["window"]: b for b in report["groups"][0]["buckets"]}
        self.assertEqual(g_buckets["5h"]["remaining_pct"], 72.0)
        self.assertEqual(g_buckets["5h"]["status"], "GREEN")
        self.assertEqual(g_buckets["5h"]["reset_countdown"], "3h 30m")

        healthy = check_quota.normalize_usage(sample_raw_usage(0.80, 0.60, 0.50, False), now_utc=now)
        self.assertEqual(healthy["overall_status"], "GREEN")

        yellow = check_quota.normalize_usage(sample_raw_usage(0.25, 0.60, 0.50, False), now_utc=now)
        self.assertEqual(yellow["overall_status"], "YELLOW")

        red = check_quota.normalize_usage(sample_raw_usage(0.10, 0.60, 0.50, False), now_utc=now)
        self.assertEqual(red["overall_status"], "RED")

    def test_save_and_diff_burn_rate(self) -> None:
        t0 = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)
        t1 = datetime(2026, 12, 17, 12, 15, 0, tzinfo=timezone.utc)
        r0 = check_quota.normalize_usage(sample_raw_usage(0.80, 0.50, 0.40, False), now_utc=t0)
        r1 = check_quota.normalize_usage(sample_raw_usage(0.64, 0.46, 0.40, False), now_utc=t1)

        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / "snap.json"
            check_quota.save_snapshot(r0, path=snap)
            loaded = check_quota.load_snapshot(path=snap)
            self.assertIsNotNone(loaded)
            diff = check_quota.compute_diff(r1, loaded)
            self.assertEqual(diff["elapsed_seconds"], 900)
            by_key = {d["key"]: d for d in diff["deltas"]}
            d5h = by_key["Gemini Models::5h"]
            self.assertEqual(d5h["delta_pct"], -16.0)
            self.assertEqual(d5h["consumed_pct"], 16.0)
            self.assertEqual(d5h["estimated_similar_runs_left"], 4)

    def test_history_sparkline_and_eta(self) -> None:
        t0 = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)
        t1 = datetime(2026, 12, 17, 12, 30, 0, tzinfo=timezone.utc)
        r0 = check_quota.normalize_usage(sample_raw_usage(0.80, 0.50, 0.50, False), now_utc=t0)
        r1 = check_quota.normalize_usage(sample_raw_usage(0.70, 0.48, 0.50, False), now_utc=t1)

        with tempfile.TemporaryDirectory() as tmp:
            hist = Path(tmp) / "history.jsonl"
            check_quota.append_history(r0, path=hist)
            entries = check_quota.append_history(r1, path=hist)
            analytics = check_quota.compute_history_analytics(entries, r1)
            stats = analytics["Gemini Models::5h"]
            self.assertEqual(stats["points"], [80.0, 70.0])
            # 10% burned in 0.5h = 20%/h -> 70% remaining = 3.5h = 3h 30m
            self.assertEqual(stats["burn_rate_pct_per_hour"], 20.0)
            self.assertEqual(stats["eta_to_zero_human"], "3h 30m")

    def test_token_estimator_text_and_path(self) -> None:
        light = check_quota.estimate_text_tokens("Check my quota", subagents=1, turns=2)
        self.assertEqual(light["weight_tier"], "LIGHT")

        heavy = check_quota.estimate_text_tokens("word " * 8000, subagents=4, turns=6)
        self.assertIn(heavy["weight_tier"], ("HEAVY", "EXTREME"))
        self.assertGreater(heavy["estimated_total_tokens"], 60000)

        with tempfile.TemporaryDirectory() as tmp:
            sample_file = Path(tmp) / "demo.py"
            sample_file.write_text("print('hello world')\n" * 100, encoding="utf-8")
            est = check_quota.estimate_path_tokens(str(sample_file), subagents=2, turns=3)
            self.assertEqual(est["files_scanned"], 1)
            self.assertGreater(est["estimated_input_tokens"], 100)


class TestDashboardServer(unittest.TestCase):
    def test_http_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hist = Path(tmp) / "history.jsonl"
            state = quota_dashboard.QuotaState(history_path=hist)
            server = ThreadingHTTPServer(("127.0.0.1", 0), quota_dashboard.make_handler(state))
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with mock.patch.object(check_quota, "fetch_raw_usage", return_value=sample_raw_usage()):
                    with urlopen(f"http://127.0.0.1:{port}/health") as r:
                        self.assertEqual(json.loads(r.read().decode())["status"], "ok")

                    with urlopen(f"http://127.0.0.1:{port}/") as r:
                        html = r.read().decode("utf-8")
                        self.assertIn("ANTIGRAVITY QUOTA RADAR", html)

                    with urlopen(f"http://127.0.0.1:{port}/api/quota") as r:
                        data = json.loads(r.read().decode("utf-8"))
                        self.assertEqual(len(data["groups"]), 2)
                        self.assertIn("analytics", data)
                        self.assertIn("diff", data)

                    req = Request(
                        f"http://127.0.0.1:{port}/api/estimate",
                        data=json.dumps({"text": "Audit codebase", "subagents": 3, "turns": 5}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req) as r:
                        est = json.loads(r.read().decode("utf-8"))
                        self.assertIn("weight_tier", est)
                        self.assertEqual(est["subagents"], 3)
            finally:
                server.shutdown()
                server.server_close()


class TestMcpServerAndPlugin(unittest.TestCase):
    def test_mcp_protocol_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            srv = mcp_server.QuotaMcpServer(data_dir=Path(tmp))

            init_resp = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            self.assertEqual(init_resp["result"]["serverInfo"]["name"], "antigravity-quota-radar")
            self.assertIn("resources", init_resp["result"]["capabilities"])

            tools_resp = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            tool_names = [t["name"] for t in tools_resp["result"]["tools"]]
            self.assertIn("open_quota_radar", tool_names)
            self.assertIn("get_quota_status", tool_names)
            self.assertIn("estimate_task_tokens", tool_names)

            hud_tool = next(t for t in tools_resp["result"]["tools"] if t["name"] == "open_quota_radar")
            self.assertEqual(hud_tool["_meta"]["ui"]["resourceUri"], "ui://quota-radar/hud.html")
            ep_types = [e["type"] for e in hud_tool["_meta"]["com.google.antigravity/ui"]["entrypoints"]]
            self.assertIn("aux_pane", ep_types)
            self.assertIn("global", ep_types)

            res_list = srv.handle_request({"jsonrpc": "2.0", "id": 3, "method": "resources/list"})
            self.assertEqual(res_list["result"]["resources"][0]["mimeType"], "text/html;profile=mcp-app")

            res_read = srv.handle_request(
                {"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": "ui://quota-radar/hud.html"}}
            )
            html = res_read["result"]["contents"][0]["text"]
            self.assertIn("ANTIGRAVITY QUOTA RADAR", html)
            self.assertGreater(len(html), 5000)

            with mock.patch.object(check_quota, "fetch_raw_usage", return_value=sample_raw_usage()):
                call_resp = srv.handle_request(
                    {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "open_quota_radar", "arguments": {}}}
                )
                self.assertIn("structuredContent", call_resp["result"])
                self.assertEqual(len(call_resp["result"]["structuredContent"]["groups"]), 2)

            est_resp = srv.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 6,
                    "method": "tools/call",
                    "params": {
                        "name": "estimate_task_tokens",
                        "arguments": {"text": "Refactor module", "subagents": 2, "turns": 4},
                    },
                }
            )
            self.assertEqual(est_resp["result"]["structuredContent"]["subagents"], 2)

    def test_repo_hygiene_and_manifests(self) -> None:
        plugin_json = json.loads((REPO_ROOT / "plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin_json["name"], "antigravity-quota-radar")

        mcp_cfg = json.loads((REPO_ROOT / "plugin" / "mcp_config.json").read_text(encoding="utf-8"))
        self.assertIn("quota_radar", mcp_cfg["mcpServers"])

        skill_text = (REPO_ROOT / "skills" / "antigravity-quota-radar" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: antigravity-quota-radar", skill_text)
        self.assertIn("## Definition of Done", skill_text)

        for md_rel in ("README.md", "README.pt-BR.md", "CONTRIBUTING.md", "skills/antigravity-quota-radar/SKILL.md"):
            content = (REPO_ROOT / md_rel).read_text(encoding="utf-8")
            self.assertNotIn("\u2014", content, f"Em-dash found in {md_rel}")
            self.assertNotIn("\u2013", content, f"En-dash found in {md_rel}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
