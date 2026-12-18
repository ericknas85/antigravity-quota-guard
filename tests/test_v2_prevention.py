#!/usr/bin/env python3
"""TDD tests for v2.0 Prevention Engine (Seams 1, 2, 3, and 4)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "antigravity-quota-radar" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))


class TestV2Prevention(unittest.TestCase):
    # Seam 1: Junk-Read Guard
    def test_junk_read_guard_flags_lockfiles_minified_and_large_files(self):
        import prevention

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package-lock.json").write_text('{"lockfileVersion": 3}\n' * 10, encoding="utf-8")
            (root / "app.min.js").write_text("var a=1;var b=2;" * 40, encoding="utf-8")
            (root / "big_module.py").write_text("x = 1\n" * 300, encoding="utf-8")
            (root / "dense.log").write_text("INFO " * 4000, encoding="utf-8")
            (root / "small.py").write_text("def ok():\n    return True\n", encoding="utf-8")

            report = prevention.scan_context_paths([str(root)])
            flagged_names = {Path(item["path"]).name for item in report["flagged"]}

            self.assertIn("package-lock.json", flagged_names)
            self.assertIn("app.min.js", flagged_names)
            self.assertIn("big_module.py", flagged_names)
            self.assertIn("dense.log", flagged_names)
            self.assertNotIn("small.py", flagged_names)

            for item in report["flagged"]:
                self.assertGreater(item["estimated_tokens"], 0)
                self.assertTrue(item["alternative"])
                self.assertTrue(item["copy_instruction"])

    # Seam 2: Cache TTL and Idle Warning
    def test_cache_ttl_state_transitions_and_estimates(self):
        import prevention

        warm = prevention.evaluate_cache_state(
            last_turn_ts=1000.0,
            now_ts=1120.0,  # 2 minutes idle
            context_tokens=100000,
        )
        self.assertEqual(warm["state"], "WARM")
        self.assertFalse(warm["should_warn"])

        expiring = prevention.evaluate_cache_state(
            last_turn_ts=1000.0,
            now_ts=1250.0,  # 4m10s idle -> warn before 5m TTL
            context_tokens=100000,
        )
        self.assertEqual(expiring["state"], "EXPIRING")
        self.assertTrue(expiring["should_warn"])
        self.assertGreater(expiring["cold_restart_tokens"], expiring["compact_first_tokens"])
        self.assertGreater(expiring["estimated_quota_pct"], 0)

        cold = prevention.evaluate_cache_state(
            last_turn_ts=1000.0,
            now_ts=1350.0,  # 5m50s idle -> cold
            context_tokens=100000,
        )
        self.assertEqual(cold["state"], "COLD")
        self.assertTrue(cold["should_warn"])

        small_ctx = prevention.evaluate_cache_state(
            last_turn_ts=1000.0,
            now_ts=1260.0,
            context_tokens=15000,  # below 80k default threshold
        )
        self.assertFalse(small_ctx["should_warn"])

    # Seam 3: Prefix-Edit Guard
    def test_prefix_edit_guard_warns_without_blocking_on_rule_change(self):
        import prevention

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gemini_md = root / "GEMINI.md"
            gemini_md.write_text("# Rules v1\n", encoding="utf-8")
            (root / "README.md").write_text("# Normal doc\n", encoding="utf-8")

            baseline = prevention.snapshot_watched_files(str(root))
            gemini_md.write_text("# Rules v2 - changed mid-session\n", encoding="utf-8")

            res = prevention.detect_prefix_edits(str(root), baseline, context_tokens=95000)
            self.assertTrue(res["should_warn"])
            self.assertFalse(res["blocked"])
            self.assertEqual(len(res["changed_files"]), 1)
            self.assertTrue(res["changed_files"][0].endswith("GEMINI.md"))
            self.assertGreater(res["estimated_rebuild_tokens"], 0)

            res_small = prevention.detect_prefix_edits(str(root), baseline, context_tokens=10000)
            self.assertFalse(res_small["should_warn"])

    # Seam 4: Dedupe and Repeat-Search Detector
    def test_dedupe_and_repeat_search_detector_resets_on_compact(self):
        import prevention

        events = [
            {"type": "read", "path": "src/app.py", "start_line": 1, "end_line": 200, "tokens": 1800, "ts": 100},
            {"type": "read", "path": "src/app.py", "start_line": 10, "end_line": 100, "tokens": 900, "ts": 120},  # contained repeat
            {"type": "search", "query": "def authenticate", "tokens": 600, "ts": 130},
            {"type": "search", "query": "def authenticate", "tokens": 600, "ts": 160},  # repeat search
            {"type": "compact", "ts": 200},
            {"type": "read", "path": "src/app.py", "start_line": 1, "end_line": 200, "tokens": 1800, "ts": 210},  # after compact -> NOT a repeat
        ]

        res = prevention.detect_session_repeats(events)
        self.assertEqual(len(res["repeat_reads"]), 1)
        self.assertEqual(len(res["repeat_searches"]), 1)
        self.assertEqual(res["total_wasted_tokens"], 1500)


if __name__ == "__main__":
    unittest.main()
