#!/usr/bin/env python3
"""TDD tests for v2.2 Adoption: bounded_run helper and doctor check (Seam 6)."""

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "antigravity-quota-radar" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))


class TestV2Adoption(unittest.TestCase):
    def test_bounded_run_preserves_exit_code_keeps_errors_and_saves_full_log(self):
        import bounded_run

        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp)
            # Command outputs 60 lines including an ERROR line in the middle, exits with code 3
            cmd = [
                sys.executable,
                "-c",
                "import sys\nfor i in range(1, 61):\n    print('ERROR: boom at line 30' if i==30 else f'line {i}')\nsys.exit(3)\n",
            ]
            res = bounded_run.run_bounded(cmd, head_lines=5, tail_lines=5, log_dir=log_dir)

            self.assertEqual(res["exit_code"], 3)
            self.assertTrue(Path(res["full_log_path"]).is_file())
            self.assertEqual(res["total_lines"], 60)
            self.assertIn("line 1", res["bounded_output"])
            self.assertIn("ERROR: boom at line 30", res["bounded_output"])
            self.assertIn("line 60", res["bounded_output"])
            self.assertLess(len(res["bounded_output"].splitlines()), 30)

    def test_doctor_reports_actionable_checks(self):
        import doctor

        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            report = doctor.run_doctor(home_dir=fake_home, agy_bin=None, skip_live_usage=True)

            self.assertIn("overall_ok", report)
            self.assertIn("checks", report)
            names = {c["name"] for c in report["checks"]}
            self.assertIn("python_version", names)
            self.assertIn("plugin_installed", names)
            self.assertIn("skill_installed", names)
            self.assertIn("cache_writable", names)
            for c in report["checks"]:
                self.assertIn("status", c)
                self.assertIn("message", c)


if __name__ == "__main__":
    unittest.main()
