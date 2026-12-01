# Availability-Aware E-Commerce Recommendation: Specification

Revision: 2026-12-01.

## 1. Background, goal, and scope

E-commerce recommenders may recommend products that are unavailable. This project compares popularity and item-based cosine recommendations using Retailrocket behavior logs, then measures the relevance and availability trade-off when known-unavailable products are removed. The implementation uses a chronological split, weighted implicit interactions, a historical availability snapshot, and offline ranking metrics.

**In scope:** local CSV audit and preprocessing; popularity and item-based cosine models; cutoff-based availability filtering; repeat-item recommendations; ranking, coverage, exposure, and runtime evaluation; reproducible command-line outputs and automated tests.

**Out of scope:** a deployed storefront, real-time inventory, physical stock quantities, causal revenue estimates, live A/B tests, user authentication, category-aware ranking, and recommendations for visitors without training history. Views, carts, and purchases all count as future targets; purchase prediction alone is not the objective.

**Work distribution:**

| Responsibility | Member(s) | Concrete deliverables |
| --- | --- | --- |
| Select the dataset and baseline models | Ang Li | Retailrocket dataset and the popularity and item-based cosine baselines |
| Describe the software architecture | Ang Li | Architecture description, component relationships, and system diagrams |
| Prepare a test plan | Ang Li | Test cases, inputs, expected results, preconditions and postconditions |
| Measure how each step scales (do not guess) | Wuxuan Wang | Empirical measurements of pipeline stages at different input sizes |
| Build a working skeleton | Wuxuan Wang | A runnable initial implementation connecting the main pipeline stages |
| Prepare a specification | Abby Li | Project specification, scope, requirements, and constraints |

## 2. Requirements and acceptance criteria

Must requirements protect the validity of the experiment and the recommendation contract. Should requirements support reuse or keep local experiments practical, but can be deferred without changing which recommendations are correct. Stable means the rule is expected to remain fixed; evolving means its format may change; provisional means the numerical target needs validation again when the workload or environment changes.

| ID | Priority / stability | Verifiable requirement | Implementation / verification |
| --- | --- | --- | --- |
| FR-1 | Must / stable | For valid Retailrocket CSVs and a train fraction in `[0.5,1)`, create weighted CSR training interactions (view=1, addtocart=3, transaction=5), binary distinct future targets, sorted ID mappings, cutoff availability, and metadata. Use `timestamp <= cutoff` for training and `> cutoff` for testing. Reject an empty partition. | `prepare_data.py`; F-1 and timestamp-tie regression |
| FR-2 | Must / stable | For visitors with history and future targets, produce popularity and item-cosine lists of K unique training-observed items, allowing previously seen items. Remove known-unavailable items, retain unknowns, backfill by training popularity, and pad with `-1` when necessary. Compute raw/filtered Recall@K, NDCG@K and availability exposure to compare the models and filtering policy. | `recommendation_models.py`; U-2, U-3, F-2 |
| FR-3 | Should / evolving | Export both models' raw/filtered metrics, coverage, filled-slot counts and runtime as JSON, plus original item-ID arrays and evaluated-user indices. Save K, candidate count, neighbor count, thread count, cutoff and library versions. The export format may evolve as analysis needs change. | `save_model_results`, CLI; F-2 |
| NFR-1 | Must / stable | Training scores and candidate membership use only events at or before the cutoff. Availability is the latest same-item record at or before that cutoff; later records cannot affect the snapshot. No earlier record means unknown. | `asof_indices`, `popularity_ranking`; U-1, F-1, F-2 |
| NFR-2 | Must / stable | Training/target matrices share the ID mapping; output arrays have K columns and unique IDs per row excluding padding. Filtered known-unavailable exposure is zero. Invalid CLI ranges and missing required raw files return nonzero status. | Preparation/evaluation CLI; F-1, F-2, F-3 |
| NFR-4 | Should / provisional | Under the reference workload below, median wall time over three runs is at most 60 seconds for preparation and 15 seconds for both models together, including filtering, evaluation and saving results. | P-1; `benchmark_pipeline.py` |
| NFR-5 | Should / provisional | Under the same workload, process peak RSS in every repetition is at most 2,048 MiB for preparation and 1,024 MiB for the process running both models sequentially. These are separate stage limits, not a combined system-memory limit. | P-2; `benchmark_pipeline.py` |

FR-1, FR-2, NFR-1 and NFR-2 remain Must because incorrect splitting, ranking or data alignment would invalidate the experiment. FR-3 is Should because exporting reusable analysis files is less urgent than obtaining correct comparisons. Performance budgets are Should because this is an offline local experiment; slower execution affects iteration time without changing the required results.

### Performance workload and acceptance

P-1 and P-2 use the full Retailrocket dataset identified by `docs/results/validation_manifest.json`, train fraction 0.8, K=10, 100 candidates, 50 neighbors, four model threads and batches of 2,048 users. The reference environment is the local macOS arm64 host with eight logical CPUs. Run each stage in a fresh process three times; compare median full-command wall time and maximum process peak RSS with NFR-4/NFR-5. Download, audit and the benchmark controller are excluded. The [measurement protocol](performance.md) documents cache behavior, budget rationale, environment and results. Different data or hardware requires revalidation.

### Development practices and requirement history

Pinned dependencies, documented commands, offline fixture tests and excluding raw/generated data from Git remain development practices. They are documented in README and are not runtime or memory requirements. The former NFR-3 covered these practices and is retired; its ID is not reused. NFR-4 and NFR-5 add measurable performance requirements. Existing correctness requirements and their IDs remain unchanged. Cross-machine installation remains a separate validation task.

## 3. Data model, schema, and storage

Rows are anonymized visitor events or timestamped item-property observations, not inventory quantities. Raw CSVs live in `data/raw/retailrocket/`. Numeric identifiers retain their dataset values; matrix mappings use sorted int32 IDs, timestamps use int64 milliseconds, and interaction weights use float32.

| File / representation | Row and column definitions | Use |
| --- | --- | --- |
| `events.csv` | One event: `timestamp` (Unix ms), `visitorid` (visitor ID), `event` (view/addtocart/transaction), `itemid` (item ID), nullable `transactionid` (transaction ID) | Behavioral history and future labels; transaction ID is not a feature |
| `item_properties_part1/2.csv` | One property observation: `timestamp` (Unix ms), `itemid`, `property` (name/encoded property), `value` (string) | `available` values 0/1 supply historical availability; `categoryid` values are audited; other properties are unused |
| `category_tree.csv` | One category: `categoryid`, nullable `parentid` | Category-membership audit only |
| `user_ids.npy`, `item_ids.npy` | Sorted IDs; array positions define matrix rows/columns | Map original identifiers to sparse indices and back |
| `train_interactions.npz` | CSR, shape users x items; repeated train events sum their weights | Model input |
| `test_targets.npz` | CSR with same shape; unique future visitor-item pairs have value 1 | Relevance labels |
| `availability_at_cutoff.npy` | int8 vector aligned with item IDs; 0 unavailable, 1 available, -1 unknown | Filtering and exposure metrics |
| `metadata.json` | Counts, cutoff, weights, sparsity summaries, state coverage and preparation runtime | Data lineage |
| Model output directory | `user_indices.npy` indexes `user_ids.npy`; raw/filtered recommendation arrays store original item IDs or -1; `metrics.json` stores measures | Inspectable predictions and evaluation |

**Assumptions and constraints:** cutoff time is the requested timestamp quantile; ties remain together, so the exact event ratio may differ from the requested ratio. Availability is fixed at the cutoff for the entire test period. Inputs are expected to have consistent IDs, integer millisecond timestamps, and no contradictory same-item availability observations at the same timestamp. Unknown states remain eligible. Candidate items require training evidence, but ID mappings and the catalog-coverage denominator include all observed event items, including future-only items. Recall and NDCG retain all future target items in the denominator. Only visitors with both history and future targets are evaluated. Implicit interactions are not explicit preferences, and offline metrics cannot establish sales effects.

## 4. Architecture: three UML diagram types

### A. Activity diagram: offline processing flow

```mermaid
flowchart TD
    start((Start)) --> raw[Acquire four raw CSVs]
    raw --> audit[Audit files and values]
    audit --> report[Save fingerprints, checks and data profile]
    audit --> valid{Inputs valid?}
    valid -- No --> stop[Exit with error]
    valid -- Yes --> split[Chronological split and ID mapping]
    split --> sparse[Build sparse interactions and targets]
    sparse --> snapshot[Resolve availability at cutoff]
    snapshot --> models[Fit popularity and cosine models]
    models --> rank[Rank training-observed candidates]
    rank --> filter[Remove unavailable items and backfill]
    filter --> metrics[Evaluate raw and filtered lists]
    metrics --> save[Save arrays and JSON]
    save --> finish((End))
```

**Description:** shows the command-line workflow and the invalid-input branch from acquisition through saved evaluation. **Why this type:** activity diagrams make processing order and decisions visible. Traces FR-1, FR-2, FR-3 and NFR-2.

### B. Sequence diagram: recommendation and availability interaction

```mermaid
sequenceDiagram
    actor Analyst
    participant CLI as Evaluation CLI
    participant Store as Processed files
    participant Model as Popularity / cosine
    participant Filter as Availability filter
    participant Eval as Metrics
    Analyst->>CLI: Run with K and model parameters
    CLI->>Store: Load history, targets, IDs, cutoff states
    Store-->>CLI: Aligned sparse matrices and vectors
    CLI->>Model: Fit using training interactions
    Model-->>CLI: Ranked candidates for eligible visitors
    CLI->>Filter: Candidates, cutoff states, popularity order
    Filter-->>CLI: Unique eligible Top K with -1 padding
    CLI->>Eval: Raw/filtered lists and future targets
    Eval-->>CLI: Ranking, coverage and exposure metrics
    CLI->>Store: Save predictions, metrics, run context
    CLI-->>Analyst: Print results
```

**Description:** shows how model ranking, availability policy, and evaluation exchange data. **Why this type:** sequence diagrams expose the order in which training inputs and future labels are used; targets are supplied to evaluation, not model fitting. Traces FR-2, FR-3 and NFR-1.

### C. Class diagram: logical domain data model

```mermaid
classDiagram
    class Visitor {
        int visitor_id
    }
    class Event {
        int64 timestamp_ms
        string event_type
        float weight
    }
    class Item {
        int item_id
    }
    class AvailabilityObservation {
        int64 timestamp_ms
        int state_0_or_1
    }
    class Recommendation {
        int rank
        string model
        bool filtered
    }
    Visitor "1" --> "0..*" Event : generates
    Item "1" --> "0..*" Event : referenced by
    Item "1" --> "0..*" AvailabilityObservation : has
    Visitor "1" --> "0..*" Recommendation : receives
    Item "1" --> "0..*" Recommendation : appears in
```

**Description:** defines entity relationships and cardinalities; availability is a series of observations rather than a permanent item field. These are logical entities represented by CSVs/arrays, not Python classes. **Why this type:** a class diagram clarifies identifiers, relationships, and the schema independently of the procedural code. Traces FR-1 and NFR-2.

## 5. Selected test cases

All selected cases are automated. Preconditions include installed dependencies; each functional case uses an isolated temporary directory and synthetic CSVs, and cleans it up afterward. Current results and requirement coverage are recorded in [implementation validation](validation.md).

| ID / requirement | Preconditions; inputs and steps | Expected results and postconditions |
| --- | --- | --- |
| U-1 / NFR-1 | Sorted availability history: item 10 at t=100/300; item 20 at t=200. Call `asof_indices` for (10,99), (10,200), (20,250), (30,250). | Indices `[-1,0,2,-1]`; future states and other-item states cannot match. Inputs unchanged; no files written. `test_asof_join_uses_only_state_at_or_before_query_time` |
| U-2 / FR-2 | States `[0,1,-1,1]`, candidates `[0,2]`, popularity `[0,1,2,3]`, K=3. Run the filter. | `[2,1,3]`: known-unavailable item removed, unknown retained, popularity fills slots without duplication. Inputs unchanged; no files written. `test_filter_excludes_known_unavailable_and_keeps_unknown` |
| U-3 / FR-2/3 | One visitor targets items 1 and 3. Evaluate `[1,0,3]` at K=3, then `[-1,1]` at K=2. | First recall=1 and NDCG=`1.5/(1+1/log2(3))`; padded recall=0.5 and NDCG=`(1/log2(3))/(1+1/log2(3))`. Empty positions retain their rank and are excluded from slot/exposure counts. No files written. `test_metrics_use_original_rank_and_known_relevance` |
| F-1 / FR-1, NFR-1/2 | Ten unsorted fixture events, two visitors, five items, two property files and a category tree. Copy with offline downloader, audit, prepare at default 80%. | Exit 0; cutoff=72, train/test=8/2, training catalog=4; exact matrices match fixture; states `[1,0,-1,1,1]` ignore changes at 75/85. All processed files persist until cleanup. `test_f01_offline_acquisition_audit_and_temporal_preparation` |
| F-2 / FR-2/3, NFR-1/2 | Use F-1 fixture; run both models with K=6, candidate count=8, neighbors=2, threads=1. | Exit 0; both models save 2x6 arrays. Raw contains items {10,20,30,40}, filtered {10,30,40}; all other slots=-1. Item 50 is future-only and absent. Raw recall=0.5, filtered recall=0; filtered unavailable exposure=0. Parameters and environment saved. `test_f02_two_model_evaluation_with_small_catalog` |
| F-3 / NFR-2 | Fresh fixture and no result directory. Run prepare with fraction=1; run model with K=10/candidates=5; remove events.csv and run audit. | Each command exits nonzero with an explanatory error. No evaluation summary is created. Temporary fixture remains isolated. `test_f03_invalid_inputs_fail_without_success_metrics` |

Additional regression tests cover CSV blank lines/missing trailing newline, empty data, unknown events, duplicate recommendations, all-unavailable catalogs, popularity ties, timestamp ties and visitors without overlapping history/targets. These supplement U-1–U-3 and F-1–F-3.


### Performance cases

| ID / requirement | Preconditions, inputs and steps | Expected results and postconditions |
| --- | --- | --- |
| P-1 / NFR-4 | Matching full-data hashes, dependencies installed, and the reference host available. Run `python benchmark_pipeline.py` from the repository root. It prepares data and runs both models three times in fresh processes with the fixed parameters above. | Every stage exits successfully; median preparation time ≤60 seconds and median combined-model command time ≤15 seconds. The JSON report records all repetitions, environment, parameters and source/input hashes. Temporary arrays are removed; existing processed data and model outputs are untouched. |
| P-2 / NFR-5 | Use the same invocation and repetitions as P-1. Read each stage's lifetime peak RSS from the fresh process. | Every preparation run is ≤2,048 MiB and every model run is ≤1,024 MiB. Report per-run peaks and their maximum; a breach yields failed status and a nonzero benchmark exit. The limits concern the measured process, not other applications or future subprocess workers. |

Performance checks use the full dataset and run separately from the small offline correctness suite. Passing U/F cases does not establish P-1 or P-2.
