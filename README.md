# Availability-Aware E-Commerce Recommendation

An offline Retailrocket pipeline that compares popularity and item-based cosine recommendations before and after historical availability filtering. It measures relevance, catalog coverage and unavailable-item exposure. The data records availability states, not physical inventory quantities.

## Documentation

- [Specification](docs/project_spec.md): scope, requirements, data model, architecture and test cases.
- [Implementation validation](docs/validation.md): requirement evidence, changes from the original specification and verification limits.
- [Performance](docs/performance.md): runtime/memory budgets, scaling measurements and reproduction commands.
- [Data quality](docs/data_quality.md): input checks, warning policy and audit report format.
- [Saved results](docs/results/README.md): small JSON records with metrics and source/input hashes.

## Install and test

Use Python 3.13.2. From the repository root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
.venv/bin/python -m pip check
.venv/bin/python -m unittest discover -s tests -v
```

The lockfile pins the installed environment; `requirements.txt` lists direct dependencies. The tests use synthetic data and require no Kaggle account, dataset download or network after installation. A fresh environment on the reference macOS host passed all 36 tests on December 1, 2026. See the [test definitions](docs/project_spec.md#5-selected-test-cases) and [verification record](docs/results/repository_validation_2026-12-01.json).

## Run the pipeline

```bash
.venv/bin/python download_dataset.py
.venv/bin/python audit_data.py data/raw/retailrocket
.venv/bin/python prepare_data.py data/raw/retailrocket
.venv/bin/python recommendation_models.py data/processed
```

Run the commands in order and stop if the audit fails. It is a separate command, not automatically called by preparation. The downloader places `events.csv`, `item_properties_part1.csv`, `item_properties_part2.csv` and `category_tree.csv` in `data/raw/retailrocket/`. To copy an existing dataset without network access:

```bash
.venv/bin/python download_dataset.py --source-dir /path/to/retailrocket/csvs
```

The downloader's `--output-dir` changes the destination; existing CSVs there are replaced. Raw data and generated outputs are excluded from Git.

Preparation uses the global 80th-percentile timestamp, keeping tied timestamps together. It builds CSR interactions weighted view=1, addtocart=3 and transaction=5, binary future targets, and each item's latest availability at or before the cutoff. Candidate items require training history; previously seen items remain eligible. Filtering removes known-unavailable items, retains unknown states, backfills with training popularity without duplicates and pads shortages with `-1`.

Evaluation includes visitors with both training history and future targets. Targets retain unavailable and future-only items, so filtering can lower recall. Catalog coverage uses all event items. Availability stays fixed at the cutoff; these results do not measure cold-start performance or causal sales effects.

## Outputs

| Location | Contents |
| --- | --- |
| `data/processed/` | Sparse training/target matrices, original ID mappings, cutoff states and metadata |
| `outputs/data_quality/audit_report.json` | Validation status, source fingerprints, diagnostics and profiles |
| `outputs/popularity/`, `outputs/item_based_cosine/` | Raw/filtered original item-ID arrays, evaluated-user indices and metrics |
| `outputs/evaluation_summary.json` | Shared cutoff, parameters, evaluation policy and library versions |
| `docs/results/` | Saved measurement and verification records |

Recommendation arrays have shape `(evaluated_visitors, k)` and contain original item IDs or `-1`. `user_indices.npy` points to rows of `user_ids.npy`, not directly to original visitor IDs.

The saved full-data run evaluates 24,735 visitors. Item cosine Recall@10 changes from 0.1501 to 0.0837 after filtering, while known-unavailable exposure falls from 47.7% to zero. Exact values and provenance are in [saved results](docs/results/README.md).

## Performance and scaling

After acquiring and validating the full dataset:

```bash
.venv/bin/python benchmark_pipeline.py --report outputs/performance_report.json
.venv/bin/python benchmark_scaling.py --report outputs/scaling_report.json
```

`benchmark_pipeline.py` checks NFR-4/NFR-5 over three full-data repetitions: median preparation time ≤60 seconds, combined-model time ≤15 seconds, and per-run peak RSS ≤2,048/1,024 MiB respectively. An exceeded budget returns a nonzero exit status.

`benchmark_scaling.py` measures audit, preparation and both models at 10%, 25%, 50% and 100% visitor samples. Sampling is deterministic, retains complete user histories and keeps property tables fixed. Both tools use temporary outputs and leave existing processed data and predictions intact. Reports contain per-run measurements, environment and source/input hashes. See [performance](docs/performance.md) for results, timing boundaries and limitations.

## Continuous integration

[GitHub Actions](.github/workflows/tests.yml) installs the lockfile, runs `pip check`, and runs the offline test suite on pushes and pull requests using Ubuntu 24.04 and Python 3.13.2. No Retailrocket download or performance benchmark is needed for CI.

After pushing, open [Actions → Tests](https://github.com/AngLi067/DSC200_Group_Project/actions/workflows/tests.yml). Select a run to inspect installation and test logs; manual runs are available through **Run workflow** once the workflow is on the default branch. The workflow is configured locally, but its first remote result has not yet been verified.
