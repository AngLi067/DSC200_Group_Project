"""Check full-data runtime and peak RSS budgets on a local macOS/Linux host."""

import argparse
from datetime import datetime, timezone
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter

from retailrocket_tools.io import fingerprint, write_json

ROOT = Path(__file__).resolve().parent
BUDGETS = {
    "prepare": {"median_seconds": 60.0, "max_peak_rss_mib": 2048.0},
    "recommend": {"median_seconds": 15.0, "max_peak_rss_mib": 1024.0},
}
# Each stage gets a fresh interpreter, so ru_maxrss cannot leak across stages/runs.
# The current pipeline uses native threads, not child worker processes.
RUNNER = """
import json, resource, runpy, sys
from pathlib import Path
telemetry, script, *args = sys.argv[1:]
sys.argv = [script, *args]
sys.path.insert(0, str(Path(script).resolve().parent))
try:
    runpy.run_path(script, run_name='__main__')
finally:
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    mib = rss / (1024 ** 2 if sys.platform == 'darwin' else 1024)
    Path(telemetry).write_text(json.dumps({'peak_rss_mib': mib}))
"""


def measure(command, directory):
    """Return process wall time and lifetime peak RSS; fail on a nonzero exit."""
    telemetry = directory / "rss.json"
    log = directory / "stage.log"
    telemetry.unlink(missing_ok=True)
    started = perf_counter()
    with log.open("w") as stream:
        completed = subprocess.run(
            [sys.executable, "-c", RUNNER, str(telemetry), *map(str, command)],
            cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, check=False,
        )
    elapsed = perf_counter() - started
    if completed.returncode:
        raise RuntimeError(f"Stage exited {completed.returncode}: {log.read_text()[-4000:]}")
    return {"wall_seconds": elapsed, **json.loads(telemetry.read_text())}


def assess(runs):
    """Time uses the median; memory must pass for every repetition."""
    result = {}
    for stage, bounds in BUDGETS.items():
        seconds = statistics.median(run[stage]["wall_seconds"] for run in runs)
        memory = max(run[stage]["peak_rss_mib"] for run in runs)
        result[stage] = {
            "median_seconds": seconds, "max_peak_rss_mib": memory,
            "runtime_passed": seconds <= bounds["median_seconds"],
            "memory_passed": memory <= bounds["max_peak_rss_mib"],
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_dir", type=Path, nargs="?", default=ROOT / "data/raw/retailrocket")
    parser.add_argument("--report", type=Path, default=ROOT / "outputs/performance_report.json")
    args = parser.parse_args()
    if sys.platform not in ("darwin", "linux"):
        parser.error("Peak RSS measurement supports macOS and Linux only")
    data_dir = args.data_dir.expanduser().resolve()
    report_path = args.report.expanduser().resolve()
    if report_path.is_relative_to(data_dir) or report_path.is_relative_to(ROOT / "data"):
        parser.error("The report must be outside the data directory")
    report = {"status": "running", "started_at_utc": datetime.now(timezone.utc).isoformat(),
              "budgets": BUDGETS, "runs": []}
    write_json(report_path, report)
    try:
        baseline = json.loads((ROOT / "docs/results/validation_manifest.json").read_text())
        report["raw_sha256"] = {name: fingerprint(data_dir / name)["sha256"]
                                for name in baseline["raw_file_sha256"]}
        if report["raw_sha256"] != baseline["raw_file_sha256"]:
            raise ValueError("Input hashes differ from the full Retailrocket reference dataset")
        sources = [ROOT / "prepare_data.py", ROOT / "recommendation_models.py",
                   Path(__file__).resolve(), ROOT / "requirements-lock.txt",
                   *sorted((ROOT / "retailrocket_tools").glob("*.py"))]
        report["source_sha256"] = {str(p.relative_to(ROOT)): fingerprint(p)["sha256"] for p in sources}
        report["environment"] = {
            "platform": platform.platform(), "machine": platform.machine(),
            "processor": platform.processor(), "logical_cpus": os.cpu_count(),
            "python": platform.python_version(),
            "libraries": {name: version(name) for name in ("numpy", "scipy", "implicit")},
            "thread_environment": {k: os.environ.get(k) for k in (
                "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")},
        }
        report["protocol"] = {
            "repetitions": 3, "train_fraction": 0.8, "k": 10, "candidate_k": 100,
            "neighbors": 50, "model_threads": 4, "batch_size": 2048,
            "wall_time": "Entire child process including imports, input reads and output writes",
            "memory": "Per-stage process lifetime peak RSS, including native allocations; not process-tree RSS",
            "cache": "No cache flush; input hashing precedes measurements; no discarded warm-up",
            "exclusions": "Download, audit, input hashing, benchmark controller and temporary-file cleanup",
        }
        with tempfile.TemporaryDirectory(prefix="retailrocket-benchmark-") as temp:
            temp_dir = Path(temp)
            for number in range(1, 4):
                directory = temp_dir / str(number)
                directory.mkdir()
                processed, predictions = directory / "processed", directory / "predictions"
                print(f"Run {number}/3: preparation", flush=True)
                preparation = measure([ROOT / "prepare_data.py", data_dir,
                                       "--output-dir", processed, "--train-fraction", "0.8"], directory)
                print(f"Run {number}/3: both models", flush=True)
                recommendation = measure([ROOT / "recommendation_models.py", processed,
                                          "--output-dir", predictions, "--k", "10", "--candidate-k", "100",
                                          "--neighbors", "50", "--threads", "4"], directory)
                report["runs"].append({"prepare": preparation, "recommend": recommendation})
                write_json(report_path, report)
        # Reject evidence if raw files changed during the measurements.
        after = {name: fingerprint(data_dir / name)["sha256"] for name in report["raw_sha256"]}
        if after != report["raw_sha256"]:
            raise ValueError("Raw data changed during benchmark")
        report["summary"] = assess(report["runs"])
        passed = all(s["runtime_passed"] and s["memory_passed"] for s in report["summary"].values())
        report["status"] = "passed" if passed else "failed"
    except Exception as exc:
        report.update(status="failed", error=str(exc))
        write_json(report_path, report)
        raise
    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    write_json(report_path, report)
    print(json.dumps(report["summary"], indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
