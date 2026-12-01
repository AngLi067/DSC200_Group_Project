"""Check that the benchmark cannot hide a failed run or a memory spike."""

import sys
import tempfile
from pathlib import Path
import unittest

from benchmark_pipeline import assess, measure


class PerformanceBudgetTests(unittest.TestCase):
    def test_median_time_and_worst_memory_use_different_aggregates(self):
        runs = [{"prepare": {"wall_seconds": seconds, "peak_rss_mib": memory},
                 "recommend": {"wall_seconds": 15.0, "peak_rss_mib": 1024.0}}
                for seconds, memory in [(1, 100), (60, 100), (100, 2049)]]
        result = assess(runs)
        self.assertEqual(result["prepare"]["median_seconds"], 60)
        self.assertTrue(result["prepare"]["runtime_passed"])
        self.assertFalse(result["prepare"]["memory_passed"])
        self.assertTrue(result["recommend"]["runtime_passed"])
        self.assertTrue(result["recommend"]["memory_passed"])

    def test_runtime_budget_failure_is_reported(self):
        runs = [{"prepare": {"wall_seconds": 61, "peak_rss_mib": 100},
                 "recommend": {"wall_seconds": 16, "peak_rss_mib": 100}}] * 3
        result = assess(runs)
        self.assertFalse(result["prepare"]["runtime_passed"])
        self.assertFalse(result["recommend"]["runtime_passed"])

    @unittest.skipUnless(sys.platform in ("darwin", "linux"), "RSS platform support")
    def test_stage_exit_failure_cannot_be_a_successful_measurement(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            script = directory / "stage.py"
            script.write_text("raise SystemExit(2)\n")
            with self.assertRaisesRegex(RuntimeError, "Stage exited 2"):
                measure([script], directory)

    @unittest.skipUnless(sys.platform in ("darwin", "linux"), "RSS platform support")
    def test_stage_measurement_includes_native_memory_allocation(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            script = directory / "stage.py"
            script.write_text("data = bytearray(32 * 1024 * 1024)\n")
            result = measure([script], directory)
            self.assertGreater(result["wall_seconds"], 0)
            self.assertGreaterEqual(result["peak_rss_mib"], 32)


if __name__ == "__main__":
    unittest.main()
