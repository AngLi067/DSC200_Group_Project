"""Measure audit, preparation and recommendation at four visitor sample sizes."""

import argparse
from contextlib import ExitStack
import csv
from datetime import datetime, timezone
import gc
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import sys
import tempfile

from benchmark_pipeline import ROOT, measure
from retailrocket_tools.io import fingerprint, write_json

SEED = 42
FRACTIONS = (0.1, 0.25, 0.5)


def visitor_bucket(visitor_id):
    """A stable bucket gives nested samples and retains each visitor's full history."""
    key = f"{SEED}:{int(visitor_id)}".encode("ascii")
    return int.from_bytes(hashlib.blake2b(key, digest_size=8).digest(), "big") % 10000


def sample_events(source, directories):
    """Write only sampled events; callers keep the entire product-property history."""
    counts = {fraction: 0 for fraction in directories}
    with ExitStack() as stack:
        writers = {}
        for fraction, directory in directories.items():
            directory.mkdir(parents=True, exist_ok=True)
            stream = stack.enter_context((directory / "events.csv").open("w", newline=""))
            writers[fraction] = csv.writer(stream)
        source_stream = stack.enter_context(source.open(newline="", encoding="utf-8-sig"))
        reader = csv.reader(source_stream)
        header = next(reader)
        column = header.index("visitorid")
        for writer in writers.values():
            writer.writerow(header)
        for row in reader:
            if not row:
                continue
            bucket = visitor_bucket(row[column])
            for fraction, writer in writers.items():
                if bucket < round(fraction * 10000):
                    writer.writerow(row)
                    counts[fraction] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_dir", type=Path, nargs="?", default=ROOT / "data/raw/retailrocket")
    parser.add_argument("--report", type=Path, default=ROOT / "outputs/scaling_report.json")
    args = parser.parse_args()
    if sys.platform not in ("darwin", "linux"):
        parser.error("Peak RSS measurement supports macOS and Linux only")
    raw, report_path = args.data_dir.expanduser().resolve(), args.report.expanduser().resolve()
    if report_path.is_relative_to(raw) or report_path.is_relative_to(ROOT / "data"):
        parser.error("The report must be outside the data directory")
    report = {"status": "running", "started_at_utc": datetime.now(timezone.utc).isoformat(), "samples": []}
    write_json(report_path, report)
    try:
        baseline = json.loads((ROOT / "docs/results/validation_manifest.json").read_text())
        hashes = {name: fingerprint(raw / name)["sha256"] for name in baseline["raw_file_sha256"]}
        if hashes != baseline["raw_file_sha256"]:
            raise ValueError("Expected the full reference Retailrocket dataset")
        report["raw_sha256"] = hashes
        sources = [ROOT / name for name in ("benchmark_scaling.py", "benchmark_pipeline.py", "audit_data.py",
                   "prepare_data.py", "recommendation_models.py", "requirements-lock.txt")]
        sources += sorted((ROOT / "retailrocket_tools").glob("*.py"))
        report["source_sha256"] = {str(p.relative_to(ROOT)): fingerprint(p)["sha256"] for p in sources}
        report["environment"] = {
            "platform": platform.platform(), "machine": platform.machine(), "logical_cpus": os.cpu_count(),
            "python": platform.python_version(),
            "libraries": {name: version(name) for name in ("numpy", "scipy", "implicit")},
        }
        report["protocol"] = {
            "visitor_fractions": [*FRACTIONS, 1.0], "seed": SEED,
            "sampling": "BLAKE2b-64 of '42:<visitorid>' modulo 10000; nested thresholds, full user histories",
            "property_files": "Entire property tables and category tree retained at every size",
            "repetitions_per_size": 1, "cache": "Unflushed; no discarded warm-up; ascending sample order",
            "train_fraction": 0.8, "k": 10, "candidate_k": 100, "neighbors": 50, "model_threads": 4,
            "measurement": "Fresh process per stage; full-command wall time and lifetime peak RSS",
            "exclusions": "Dataset acquisition, subset creation and controller memory",
            "budget_evidence": "Separate three-repeat full-data benchmark_pipeline.py run",
        }
        with tempfile.TemporaryDirectory(prefix="retailrocket-scaling-") as temp:
            workspace = Path(temp)
            directories = {fraction: workspace / str(fraction) / "raw" for fraction in FRACTIONS}
            sample_events(raw / "events.csv", directories)
            for directory in directories.values():
                for name in hashes:
                    if name != "events.csv":
                        (directory / name).symlink_to(raw / name)
            directories[1.0] = raw
            gc.collect()
            for fraction, data_dir in directories.items():
                work = workspace / f"run-{fraction}"
                work.mkdir()
                quality, processed, predictions = work / "quality", work / "processed", work / "predictions"
                row = {"visitor_fraction_requested": fraction}
                print(f"Sample {fraction:.0%}: audit", flush=True)
                row["audit"] = measure([ROOT / "audit_data.py", data_dir, "--output-dir", quality], work)
                audit = json.loads((quality / "audit_report.json").read_text())
                row.update(events=audit["profile"]["events"], visitors=audit["profile"]["visitors"],
                           property_records=audit["profile"]["property_records"], audit_status=audit["status"],
                           sample_input_sha256={name: item["sha256"] for name, item in audit["input_manifest"].items()})
                print(f"Sample {fraction:.0%}: preparation", flush=True)
                row["prepare"] = measure([ROOT / "prepare_data.py", data_dir, "--output-dir", processed,
                                          "--train-fraction", "0.8"], work)
                print(f"Sample {fraction:.0%}: both models", flush=True)
                row["recommend"] = measure([ROOT / "recommendation_models.py", processed, "--output-dir", predictions,
                                            "--k", "10", "--candidate-k", "100", "--neighbors", "50", "--threads", "4"], work)
                row["models"] = {name: json.loads((predictions / name / "metrics.json").read_text())
                                 for name in ("popularity", "item_based_cosine")}
                row["evaluation_context"] = json.loads((predictions / "evaluation_summary.json").read_text())
                row["preparation"] = json.loads((processed / "metadata.json").read_text())
                report["samples"].append(row)
                write_json(report_path, report)
        after = {name: fingerprint(raw / name)["sha256"] for name in hashes}
        if hashes != after:
            raise ValueError("Raw input changed during scaling measurements")
        report["status"] = "completed"
    except Exception as exc:
        report.update(status="failed", error=str(exc))
        write_json(report_path, report)
        raise
    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    write_json(report_path, report)
    print(f"Saved four measured sizes to {report_path}")


if __name__ == "__main__":
    main()
