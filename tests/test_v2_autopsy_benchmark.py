#!/usr/bin/env python3
"""TDD tests for v2.1 Weekly Autopsy Report & Honest Per-Layer Benchmark (Seams 4 & 5)."""

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "antigravity-quota-radar" / "scripts"
FIXTURE_FILE = REPO_ROOT / "tests" / "fixtures" / "sample_sessions.jsonl"
sys.path.insert(0, str(SCRIPTS_DIR))


class TestV2AutopsyAndBenchmark(unittest.TestCase):
    def test_weekly_autopsy_computes_cold_miss_share_and_exports_md_csv(self):
        import autopsy

        events = autopsy.load_session_events(FIXTURE_FILE)
        report = autopsy.build_autopsy_report(events)

        self.assertEqual(report["session_count"], 4)
        self.assertGreater(report["total_uncached_tokens"], 0)
        self.assertEqual(report["cold_miss_count"], 3)
        self.assertGreater(report["cold_miss_share_pct"], 0.0)
        self.assertGreaterEqual(len(report["sessions_ranked"]), 4)
        self.assertGreaterEqual(len(report["largest_reads"]), 3)
        self.assertEqual(report["repeat_count"], 2)

        md = autopsy.export_autopsy_markdown(report)
        self.assertIn("# Weekly Quota Autopsy Report", md)
        self.assertIn("Cold-miss share of uncached burn", md)

        csv_out = autopsy.export_autopsy_csv(report)
        self.assertIn("session_id,turns,uncached_tokens,cold_misses,junk_read_tokens,repeat_tokens", csv_out)
        self.assertIn("sess-auth-refactor", csv_out)

    def test_autopsy_fail_open_on_malformed_lines(self):
        import autopsy

        events = autopsy.parse_jsonl_lines(["not-json", '{"session_id":"s1","type":"turn","tokens":500,"ts":10}'])
        report = autopsy.build_autopsy_report(events)
        self.assertEqual(report["session_count"], 1)
        self.assertEqual(report["total_uncached_tokens"], 500)

    def test_honest_per_layer_benchmark_separates_effects(self):
        import autopsy

        events = autopsy.load_session_events(FIXTURE_FILE)
        bench = autopsy.run_layer_benchmark(events)

        self.assertEqual(bench["session_count"], 4)
        self.assertEqual(bench["turn_count"], len(events))
        layers = {row["layer"]: row for row in bench["layers"]}

        for name in ("baseline", "junk_read_guard_only", "cache_warning_only", "all_guards"):
            self.assertIn(name, layers)
            self.assertIn("raw_uncached_tokens", layers[name])
            self.assertIn("estimated_quota_impact_pct", layers[name])
            self.assertEqual(layers[name]["quota_impact_label"], "estimate")

        base_tok = layers["baseline"]["raw_uncached_tokens"]
        self.assertLess(layers["junk_read_guard_only"]["raw_uncached_tokens"], base_tok)
        self.assertLess(layers["cache_warning_only"]["raw_uncached_tokens"], base_tok)
        self.assertLess(layers["all_guards"]["raw_uncached_tokens"], layers["junk_read_guard_only"]["raw_uncached_tokens"])
        self.assertLess(layers["all_guards"]["raw_uncached_tokens"], layers["cache_warning_only"]["raw_uncached_tokens"])


if __name__ == "__main__":
    unittest.main()
