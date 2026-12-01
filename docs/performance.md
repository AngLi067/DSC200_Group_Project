# Performance validation

The pipeline is intended for local offline experiments. Its performance budgets limit how long an iteration takes and how much memory each stage uses. Correctness tests still determine whether the recommendations and metrics are valid.

## Workload and budgets

| Stage | NFR-4: median wall time, three runs | NFR-5: peak RSS in every run |
| --- | ---: | ---: |
| Preparation | ≤60 seconds | ≤2,048 MiB |
| Both models, filtering, evaluation, and saving | ≤15 seconds | ≤1,024 MiB |

Use the full Retailrocket files identified by the [input manifest](results/validation_manifest.json), with 2,756,101 events. Parameters are train fraction 0.8, K=10, 100 candidates, 50 neighbors, four model threads, and batches of 2,048 users. Both models run sequentially in one process. The reference host is the local macOS arm64 machine with eight logical CPUs. Each report records the platform, Python and library versions, thread environment, and code/input hashes. These budgets are specific to this workload and reference environment; a different host needs its own validation.

The earlier preparation observations were 38.112–45.664 seconds. The 60-second target allows room for variability. The 15-second model target includes loading and saving in addition to the earlier reported fitting/evaluation times. The separately reported model peak of 648.3 MiB motivated a 1,024 MiB model budget. Preparation is allocated 2,048 MiB separately. The limits are engineering targets; the measurements below determine whether the current implementation meets them.

## Reproduce

Run the data audit first if the CSVs have not already been validated. Then, from the repository root:

```bash
.venv/bin/python benchmark_pipeline.py data/raw/retailrocket --report outputs/performance_report.json
```

The benchmark verifies the full-data hashes, then runs preparation and the recommendation CLI three times in fresh processes. Generated files live in temporary directories and are removed afterward. It does not replace the existing `data/processed/` or model outputs. The JSON report records each run and the resulting pass/fail decisions. A failed command, changed input, or exceeded budget produces a nonzero exit and a failed report; an interrupted run cannot leave a report marked passed.

P-1 uses the median wall time of the three runs for each stage. Timing covers interpreter startup, imports, reading files, and writing outputs. Input hashing and the audit are outside the timer. No cache flush is performed, hashing reads the inputs before measurement, and no warm-up repetition is discarded. This is a repeated local-workflow measurement, not a cold-disk benchmark.

P-2 uses the maximum process peak RSS across all three runs. `resource.getrusage(RUSAGE_SELF).ru_maxrss` includes native-library allocations; the wrapper converts macOS bytes or Linux KiB to MiB. A fresh process prevents earlier stages' peaks from contaminating later measurements. The current pipeline uses threads. If it gains subprocess workers, the memory collector must be extended before these bounds can describe the whole stage.

Download time, audit runtime/memory, the benchmark controller, other applications, and temporary-file cleanup are outside these budgets. Passing this benchmark does not establish an end-to-end download-to-report time or a system-wide memory cap. The separate scaling experiment below varies the visitor sample; it does not establish asymptotic complexity.

The benchmark uses only the standard library and existing project utilities. Its small regression tests check median-versus-maximum aggregation, budget failures, stage failures, and native-memory measurement without loading Retailrocket. Full-data acceptance remains a separate command rather than a timing-sensitive unit test.


## Measured results (December 1, 2026)

| Stage | Median wall time | Maximum peak RSS | Result |
| --- | ---: | ---: | --- |
| Preparation | 40.290 s | 402.344 MiB | Both budgets passed |
| Both models, filtering, evaluation, and saving | 7.263 s | 627.625 MiB | Both budgets passed |

All three repetitions completed. The [measurement record](results/performance_2026-12-01.json) contains individual runs and hashes. These results validate NFR-4 and NFR-5 on this host; the larger memory limit for preparation is a budget, not its measured consumption. The input hashes matched the baseline both before and after the run. The runtime figures include more work than the older internal stage timers and should not be substituted into those historical records.


## Scaling experiment

Run `python benchmark_scaling.py --report outputs/scaling_report.json` after installing dependencies and acquiring the reference data. This experiment uses nested 10%, 25%, 50% and 100% visitor samples. A deterministic BLAKE2b hash with seed 42 selects visitors and retains every selected visitor's events. The full 20,275,902 property records and category tree stay fixed at every size. Each sample gets its own chronological cutoff and eligible evaluation users.

There is one measured run per size, with a fresh process for audit, preparation and the combined-model command. Inputs are processed in ascending sample order with unflushed caches. The figures below are observations without error bars; the separate three-repeat full-data check above determines compliance with the time and memory budgets.

| Visitor sample | Visitors | Events | Audit (s) | Prepare (s) | Models (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10% | 140,409 | 273,783 | 69.098 | 32.597 | 1.313 |
| 25% | 351,525 | 698,000 | 71.037 | 34.146 | 2.431 |
| 50% | 704,271 | 1,389,345 | 73.366 | 36.274 | 4.153 |
| 100% | 1,407,580 | 2,756,101 | 78.175 | 39.788 | 7.300 |

| Visitor sample | Audit peak RSS (MiB) | Preparation peak RSS (MiB) | Model peak RSS (MiB) |
| --- | ---: | ---: | ---: |
| 10% | 183.219 | 152.922 | 247.578 |
| 25% | 194.141 | 176.500 | 384.531 |
| 50% | 236.250 | 260.109 | 515.422 |
| 100% | 293.766 | 391.703 | 621.984 |

Event count grew 10.07 times from the smallest sample to the full dataset. Audit, preparation and combined-model wall time grew 1.13, 1.22 and 5.56 times respectively. Audit was the slowest measured command at full size. Audit and preparation still scan the complete property tables at small visitor samples, so their relatively flat times do not imply constant complexity when all input tables grow. Model cost and memory increase with the interaction workload; these four observations do not establish a general growth law.

The [scaling record](results/scaling_2026-12-01.json) stores the measurements, sample hashes, actual row/user counts, parameters and per-model metrics. All sampled audits passed, and both models had zero filtered known-unavailable exposure at every size. Full-data quality metrics matched the saved baseline. The sampling code and measurement procedure are included in the repository.
