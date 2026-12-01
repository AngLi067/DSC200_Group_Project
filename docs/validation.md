# Implementation validation

The submitted [M2 specification](../Group_spec.pdf) is the acceptance baseline. The [current specification](project_spec.md) records the December changes. The original correctness and export behavior is retained; retiring the development-practice requirement does not remove its implementation.

## Acceptance evidence

| Requirement | Behavior checked | Evidence |
| --- | --- | --- |
| FR-1 | Time-based split, empty-partition rejection, weights 1/3/5, binary targets, shared sorted ID mappings, cutoff availability and metadata | F-1 in [test_pipeline.py](../tests/test_pipeline.py) checks exact matrices, split counts and states. The timestamp-tie case rejects an empty test partition. [Preparation metadata](results/metadata.json) records the full-data split. |
| FR-2 | Both ranking models; training-observed candidates; repeat items allowed; unknown states retained; unavailable items removed; unique popularity backfill and `-1` padding | U-2 and the small/all-unavailable catalog cases in [test_recommendation_models.py](../tests/test_recommendation_models.py); F-2 exercises both models and excludes a future-only item. [Full-data checks](results/integration_2026-11-18.json) verify shape, uniqueness, training membership and zero filtered unavailable exposure. |
| FR-3 | Raw/filtered Recall and NDCG, coverage, exposure, filled slots, timing, original item IDs, evaluated-user indices, parameters and environment | U-3 checks hand-calculated metrics including rank gaps. F-2 checks exported lists and run parameters. [Model metrics and shared context](results/README.md) preserve full-data evidence. Export arrays use original IDs; `user_indices.npy` maps their rows into `user_ids.npy`. |
| NFR-1 | No future availability in the cutoff snapshot; no future-only candidates; unknown when no earlier state exists | U-1 covers before-first, same-item and absent-item queries. F-1 includes later product updates that must not change cutoff states. F-2 excludes future-only candidates. |
| NFR-2 | Shared matrix mapping, exactly K output columns, unique non-padding IDs, zero filtered unavailable exposure; nonzero exits for invalid parameters and missing files | Exact fixture assertions in F-1/F-2; F-3 failure cases; supporting tests for empty evaluation sets, duplicates and an all-unavailable catalog. |
| Original NFR-3 | Documented workflow, pinned environment, offline tests, saved parameters, sparse matrices, raw/generated data excluded from Git | [README](../README.md), [lockfile](../requirements-lock.txt), [.gitignore](../.gitignore), CSR fixture checks and [evaluation context](results/evaluation_summary.json). A clean environment installation was verified on the reference host. These remain development practices after the requirement was retired. |
| NFR-4 | Three-run median preparation ≤60 s; combined-model command ≤15 s | P-1 in [performance validation](performance.md); [individual runs](results/performance_2026-12-01.json). |
| NFR-5 | Every preparation run ≤2,048 MiB peak RSS; every combined-model run ≤1,024 MiB | P-2 in the same report, using fresh processes and maximum peak RSS across repetitions. |

The [test definitions](project_spec.md#5-selected-test-cases) identify U-1–U-3 and F-1–F-3. Other cases cover blank lines, a missing final newline, empty data, malformed headers, invalid types and ranges, unknown events, conflicting availability, failed-report replacement, and performance-measurement errors.

## Input checks

[audit_data.py](../audit_data.py) checks the four CSVs before preparation. Types and ranges are enforced for IDs and timestamps; required missing fields fail validation, while documented null transaction IDs and category roots are allowed. Unknown event names and availability outside 0/1 fail. Duplicate/conflicting item-time observations and category references are checked explicitly. Temporal join behavior and cross-array mappings are also tested with known fixtures.

The saved full-data audit has 17 checks, zero error-level failures and one warning check for 167 category references missing from the tree. Category features are not used by the models. Unknown product availability is an explicit state rather than a silently failed join. See [validation policy](data_quality.md) and the [audit record](results/data_quality_2026-11-18.json).

## Changes from the submitted specification

| Change | Reason and effect |
| --- | --- |
| Separate Must correctness requirements from Should exports and performance targets | The earlier uniform Must/stable classification did not communicate trade-offs. Computation of the comparison metrics is explicit in FR-2; FR-3 covers reusable exports and is evolving. The existing exports remain implemented. |
| Retire NFR-3 as a requirement, retain its development practices | Git exclusions and dependency pinning describe how the project is maintained. They are still followed but do not measure runtime behavior. The ID is not reused. |
| Add NFR-4/NFR-5 and P-1/P-2 | Define a workload, reference environment, numerical runtime/memory budgets and an executable pass/fail check. Values are engineering targets validated by measurement, not complexity guesses. |
| Retain fixed-cutoff availability, unknown-item eligibility and all future targets | These are unchanged M2 assumptions. Keeping them explicit prevents interpreting the filtered recall drop as a change in the target definition. |

## Continuous integration and reproducibility

[tests.yml](../.github/workflows/tests.yml) installs the pinned dependencies under Python 3.13.2 on Ubuntu 24.04, runs `pip check`, and runs the full offline unittest suite on pushes, pull requests and manual dispatches. It does not download Retailrocket or run host-specific performance budgets.

Local verification used a new virtual environment, installed only `requirements-lock.txt`, passed `pip check`, and passed all 36 tests. The [local record](results/repository_validation_2026-12-01.json) identifies the tested files. This is local evidence, not a GitHub Actions result. The workflow has not been pushed or run on GitHub during this review; the [Actions page](https://github.com/AngLi067/DSC200_Group_Project/actions) must show a successful run for the submitted commit before CI can be considered verified.

The measured runtime/memory budgets apply to the reference host. A clean installation on that host does not establish installation or performance on every platform. The input audit must be run explicitly; preprocessing does not invoke it automatically. Online Kaggle acquisition, cold-start visitors, live stock quantities and causal sales effects remain outside the test coverage or project scope.
