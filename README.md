# fpipe: Deterministic Feature Pipeline and Recommender PoC

A config-driven, byte-for-byte reproducible ML pipeline (ingestion, transformation, feature engineering, model selection, training set, serving) that runs locally on SQLite and maps stage-by-stage onto AWS managed services.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-2.x-150458?logo=pandas&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.3%2B-F7931E?logo=scikitlearn&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-local%20store-003B57?logo=sqlite&logoColor=white)

## Table of Contents

1. [Overview](#overview)
2. [Key Features](#key-features)
3. [Tech Stack](#tech-stack)
4. [Architecture](#architecture)
5. [Directory Structure](#directory-structure)
6. [File Reference](#file-reference)
7. [Getting Started](#getting-started)
8. [How to Run](#how-to-run)
9. [Usage / CLI Reference](#usage--cli-reference)
10. [Configuration](#configuration)
11. [Deployment (AWS mapping)](#deployment-aws-mapping)
12. [Troubleshooting / Notes](#troubleshooting--notes)
13. [Credits](#credits)

## Overview

Feature pipelines often drift: features depend on wall-clock time, labels leak from the future, and adding a feature means writing new code. `fpipe` is a proof of concept that addresses those problems with a small, fully deterministic design:

- **Same input + same code = byte-identical output**, enforced by a test that hashes two runs.
- **Adding a feature is a YAML edit**: a compiler turns feature specs into windowed SQL.
- **Point-in-time correctness**: features are computed "as of" a `logical_date`; labels come strictly from the future window.

It contains two tracks that share the same config and conventions:

1. **Feature pipeline** (`fpipe/`): an ecommerce order dump goes through landing, warehouse, compiled features, an offline feature store and a point-in-time churn training set.
2. **Recommender** (`fpipe/rec/`): RetailRocket implicit-feedback events go through a time-based split, candidate generation, a PyCaret-style model leaderboard, a champion model and top-N recommendations.

It is aimed at ML/data engineers who want a local, inspectable reference for a feature store and recommender workflow before moving it to managed cloud services. The design notes behind it are in `docs/plan.md`.

## Key Features

- **No-code feature definitions**: `features/customer_features.yaml` declares features (`count`, `count_distinct`, `sum`, `avg`, `max`, `min`, `days_since_max`) with a window in days; `fpipe/compiler.py` compiles them to conditional-aggregation SQL.
- **Deterministic by contract**: windows are relative to `logical_date` (never wall-clock), sorts are stable with explicit tie-breaks, all sklearn models use a fixed seed, and `tests/test_determinism.py` compares sha256 hashes across runs.
- **Fail-closed validation**: `fpipe/validate.py` aborts the run on zero rows, null keys, unparseable dates, negative quantities, `_rate` features outside [0, 1], or malformed feature specs.
- **Idempotent offline feature store**: snapshots keyed by `logical_date`; re-running the same date replaces only that snapshot.
- **Leak-free training set**: churn label `churned_next_<horizon>d` is computed only from `(logical_date, logical_date + horizon]`.
- **Two-stage recommender**: co-visitation kNN and popularity candidates, then a ranker chosen from a leaderboard.
- **PyCaret-style model selection**: baselines (`popularity`, `covisitation`) compete with `logistic_regression`, `decision_tree`, `random_forest`, `gradient_boosting` and a custom `MLPClassifier` on NDCG@K over a user-grouped holdout; `SelectKBest` (mutual information) feature selection.
- **Pluggable models**: add any object with `fit`/`predict_proba` in `fpipe/rec/custom_models.py` and list it in config.
- **Minimal dependencies**: pandas, numpy, scikit-learn, PyYAML, pytest. No xgboost, torch or Spark.
- **Read-only AWS preflight scripts**: check an AWS account for the services the cloud version would use, using only `list`/`describe`/`get` calls.

## Tech Stack

| Layer | Technology |
| --- | --- |
| Language | Python 3.10+ |
| Data processing | pandas, numpy |
| Storage (local stand-ins) | SQLite (`landing.db`, `warehouse.db`, `feature_store.db`, `rec.db`) |
| Feature specs / config | YAML (PyYAML) |
| ML / model selection | scikit-learn (LogisticRegression, DecisionTree, RandomForest, GradientBoosting, MLPClassifier, SelectKBest) |
| Testing | pytest |
| Build helpers | GNU Make |
| Cloud mapping (docs + preflight only) | AWS CLI: S3, Glue, Athena, EMR Serverless, SageMaker, Bedrock |

## Architecture

```mermaid
flowchart LR
    subgraph T1[Track 1: Feature pipeline]
        A[dataset/ecommerce_data.csv] -->|landing.py| B[(landing.db<br/>raw_orders)]
        B -->|warehouse.py + validate| C[(warehouse.db<br/>orders_clean)]
        Y[features/*.yaml] -->|compiler.py| S[SQL per feature group]
        C --> F[features.py]
        S --> F
        F -->|validate| G[(feature_store.db)]
        G -->|training.py| H[data/training_set.csv]
    end
    subgraph T2[Track 2: Recommender]
        E[events_sample.csv] -->|interactions.py| I[weighted interactions<br/>time-based split]
        I -->|ranking_dataset.py| J[candidates + features + labels]
        J -->|compare.py + registry.py| K[leaderboard -> champion]
        K -->|serve.py| L[data/recommendations.csv]
    end
    P[config/pipeline.yaml] -.-> T1
    P -.-> T2
```

**Track 1** reads the source CSV as text into a raw landing table (a faithful copy, Latin-1 decoded), cleans and casts it into `orders_clean` (dates parsed as `DD-MM-YYYY`, an `is_late` flag derived), runs the SQL compiled from each feature YAML as of `logical_date`, validates the result and writes it to the feature store. `training.py` then joins features with a churn label taken only from the future window.

**Track 2** weights events by intent (`view=1`, `addtocart=3`, `transaction=5`), splits by time quantile, generates candidates per user (co-visitation top-N plus popularity top-M, minus already-seen items), attaches features (`covis_score`, `item_pop`, `item_pop_rank`, `user_activity`, `user_distinct_items`), labels candidates from the test window, and trains every configured model. The leaderboard is ranked by `primary_metric`; the top row (the champion) scores candidates to produce top-K recommendations.

The local SQLite stages stand in for managed services: `landing.db` for an S3 raw lake, `warehouse.db` for a Glue/Athena warehouse, `feature_store.db` for the SageMaker Feature Store offline store.

## Directory Structure

```
feature-pipeline/
├── Makefile                          # convenience targets: install, run, hash, test, preflight, clean
├── requirements.txt                  # pandas, numpy, scikit-learn, pyyaml, pytest
├── CLAUDE.md                         # architecture notes and invariants for Claude Code
├── config/
│   └── pipeline.yaml                 # single source of truth: run_id, logical_date, paths, label horizon, recommender params
├── features/
│   └── customer_features.yaml        # no-code feature specs (recency, frequency, monetary, behaviour)
├── fpipe/                            # Track 1: feature pipeline package
│   ├── __init__.py                   # package docstring and version
│   ├── run.py                        # ▶ CLI orchestrator (python -m fpipe.run <stage>)
│   ├── config.py                     # loads pipeline.yaml and resolves paths against the repo root
│   ├── landing.py                    # stage 1: CSV -> landing.db raw_orders (text, Latin-1)
│   ├── warehouse.py                  # stage 2: clean/cast -> warehouse.db orders_clean
│   ├── compiler.py                   # stage 3: feature YAML -> deterministic windowed SQL
│   ├── features.py                   # stage 4: run compiled SQL, validate feature frames
│   ├── feature_store.py              # stage 5: idempotent snapshot write to feature_store.db
│   ├── training.py                   # stage 6: point-in-time churn training set
│   ├── validate.py                   # fail-closed data-quality gates
│   ├── utils.py                      # SQLite connect + order-independent DataFrame sha256
│   └── rec/                          # Track 2: recommender
│       ├── __init__.py               # package docstring
│       ├── run.py                    # ▶ CLI (python -m fpipe.rec.run <stage>)
│       ├── interactions.py           # weighted interaction log + time-based split
│       ├── models.py                 # popularity baseline + co-visitation kNN
│       ├── evaluate.py               # Recall/Precision/MAP/NDCG@K + coverage
│       ├── ranking_dataset.py        # candidate generation + features + labels
│       ├── registry.py               # baseline scorers + sklearn models for the leaderboard
│       ├── custom_models.py          # custom models (MLPClassifier example) merged into the registry
│       ├── compare.py                # leaderboard: feature selection, training, ranking, champion
│       └── serve.py                  # champion scores candidates -> recommendations.csv
├── tests/
│   ├── test_pipeline.py              # end-to-end run of Track 1
│   ├── test_determinism.py           # two runs must produce identical hashes
│   └── test_rec.py                   # end-to-end run of Track 2 (leaderboard + serving)
├── dataset/
│   ├── ecommerce_data.csv            # source order data for Track 1 (~24 MB, ~113k rows)
│   └── recommendation_system/
│       ├── category_tree.csv         # RetailRocket category hierarchy
│       └── sample/                   # committed RetailRocket samples used by Track 2
│           ├── README.md             # schema notes for the sample files
│           ├── events_sample.csv     # 150k events (view / addtocart / transaction)
│           ├── item_properties_sample.csv  # 5k item property rows
│           └── category_tree.csv     # copy of the category hierarchy
├── docs/
│   ├── plan.md                       # design document for the full open-source batch feature platform
│   └── *.png                         # architecture diagrams
└── .claude/skills/                   # Claude Code skills for the AWS mapping (read-only by default)
    ├── deploy-feature-pipeline-aws/
    │   ├── SKILL.md                  # local stage -> AWS service mapping and guardrails
    │   ├── references/aws_architecture.md
    │   └── scripts/preflight_check.py     # ▶ read-only AWS readiness check
    └── deploy-recommender-sagemaker/
        ├── SKILL.md                  # managed recommender plan (Autopilot / built-ins / custom)
        ├── references/               # model-selection.md, sagemaker_fm_architecture.md
        └── scripts/preflight_check.py     # ▶ read-only SageMaker readiness check
```

Generated at runtime (gitignored): `data/` with `landing.db`, `warehouse.db`, `feature_store.db`, `training_set.csv`, `rec.db`, `recommendations.csv`.

## File Reference

| File | Purpose | How / when to run |
| --- | --- | --- |
| ▶ `fpipe/run.py` | Runs Track 1 stages | `python -m fpipe.run all` (or `landing`, `warehouse`, `features`, `training`, `hash`) |
| ▶ `fpipe/rec/run.py` | Runs Track 2 stages | `python -m fpipe.rec.run all` (or `build`, `eval`, `leaderboard`, `serve`) |
| ▶ `Makefile` | Shortcuts for Track 1, tests and preflight | `make install`, `make run`, `make hash`, `make test`, `make preflight`, `make clean` |
| ▶ `tests/` | End-to-end and determinism tests | `python -m pytest -q` |
| ▶ `.claude/skills/deploy-feature-pipeline-aws/scripts/preflight_check.py` | Read-only AWS readiness check (STS, SageMaker, S3, Glue, Athena, EMR Serverless, Bedrock) | `python .claude/skills/deploy-feature-pipeline-aws/scripts/preflight_check.py --region <region>` |
| ▶ `.claude/skills/deploy-recommender-sagemaker/scripts/preflight_check.py` | Read-only SageMaker readiness check for the recommender | `python .claude/skills/deploy-recommender-sagemaker/scripts/preflight_check.py --region <region>` |
| `config/pipeline.yaml` | All paths and parameters | Edit to change `logical_date`, inputs, horizons, model list |
| `features/customer_features.yaml` | Feature definitions | Edit to add/remove features; re-run `python -m fpipe.run all` |
| `fpipe/rec/custom_models.py` | Register your own ranker | Add a model, then list its key under `rec.ranker.models` |
| `fpipe/*.py`, `fpipe/rec/*.py` (others) | Pipeline stages | Imported by the CLIs; not run directly |
| `docs/plan.md` | Design rationale | Read only |

## Getting Started

### Prerequisites

- Python 3.10 or newer (the code uses `X | None` type syntax)
- `make` (optional; on Windows run the Python commands directly)
- AWS CLI v2 with configured credentials (only for the optional preflight scripts)

### Clone and install

```bash
git clone https://github.com/SprshGupta/feature-pipeline.git
cd feature-pipeline
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt    # or: make install
```

### Environment variables

The local pipeline needs no environment variables or credentials. The optional preflight scripts call the `aws` CLI and use its standard credential chain:

| Variable | Required | Description |
| --- | --- | --- |
| `AWS_PROFILE` / `AWS_ACCESS_KEY_ID` + `AWS_SECRET_ACCESS_KEY` | Only for preflight | Credentials used by the AWS CLI (read-only calls). |

### Data

- `dataset/ecommerce_data.csv` and `dataset/recommendation_system/sample/` are included, so both tracks run out of the box.
- The full RetailRocket files (`events.csv`, `item_properties_part1.csv`, `item_properties_part2.csv`, roughly 1 GB together) are not committed. To use them, download the RetailRocket ecommerce dataset, place the files in `dataset/recommendation_system/`, and point `paths.events_csv` in `config/pipeline.yaml` at `events.csv`.

## How to Run

### Track 1: feature pipeline (`fpipe/run.py`)

```bash
python -m fpipe.run all          # landing -> warehouse -> features -> feature store -> training set
python -m fpipe.run hash         # same as all, then prints DETERMINISM_HASHES=<group>:<sha256>
python -m fpipe.run landing      # individual stages (each assumes the previous stages ran)
python -m fpipe.run warehouse
python -m fpipe.run features
python -m fpipe.run training
python -m fpipe.run all --config path/to/other.yaml
```

### Track 2: recommender (`fpipe/rec/run.py`)

```bash
python -m fpipe.rec.run all          # interactions -> candidates -> leaderboard -> serve top-K
python -m fpipe.rec.run build        # interactions + time split only
python -m fpipe.rec.run eval         # popularity vs co-visitation baselines (JSON metrics)
python -m fpipe.rec.run leaderboard  # model comparison + champion, no serving
python -m fpipe.rec.run serve        # leaderboard + write recommendations
```

### Tests (`tests/`)

```bash
python -m pytest -q              # or: make test
```

The tests run both CLIs as subprocesses and write to `data/`.

### Makefile targets

| Target | Runs |
| --- | --- |
| `make install` | `pip install -r requirements.txt` |
| `make run` | `python -m fpipe.run all` |
| `make hash` | `python -m fpipe.run hash` |
| `make test` | `python -m pytest -q` |
| `make preflight` | feature-pipeline AWS preflight (read-only) |
| `make clean` | `rm -rf data` |

Override the interpreter with `make run PY=python3`.

## Usage / CLI Reference

### Outputs

| Path | Produced by | Contents |
| --- | --- | --- |
| `data/landing.db` | `fpipe.run landing` | `raw_orders` table (all columns as text + `_run_id`) |
| `data/warehouse.db` | `fpipe.run warehouse` | `orders_clean` table |
| `data/feature_store.db` | `fpipe.run features` | one table per feature group, snapshots keyed by `logical_date` |
| `data/training_set.csv` | `fpipe.run training` | features + `churned_next_90d` label |
| `data/rec.db` | `fpipe.rec.run` | interactions table |
| `data/recommendations.csv` | `fpipe.rec.run all` / `serve` | top-K items per user from the champion |

### Adding a feature

Append an entry to `features/customer_features.yaml`:

```yaml
  - name: sales_sum_7d
    column: sales_per_order
    aggregation: sum          # count | count_distinct | sum | avg | max | min | days_since_max
    window_days: 7            # 0 = lifetime
    fillna: 0.0
```

Then run `python -m fpipe.run all`; the new column appears in the feature store and training set. Feature names ending in `_rate` are validated to lie in [0, 1].

### Adding a ranker model

In `fpipe/rec/custom_models.py`, add a factory to the dict returned by `register(seed)` (any object with `fit(X, y)` and `predict_proba(X)`), then add its key to `rec.ranker.models` in `config/pipeline.yaml`. If it tops the leaderboard it becomes the champion used for serving.

## Configuration

`config/pipeline.yaml` (paths are resolved relative to the repo root):

| Key | Default | Meaning |
| --- | --- | --- |
| `run.run_id` | `poc-001` | Tag written into the landing table |
| `run.logical_date` | `2022-09-30` | "As of" date for all feature windows |
| `paths.source_csv` | `dataset/ecommerce_data.csv` | Track 1 input |
| `paths.events_csv` | `dataset/recommendation_system/sample/events_sample.csv` | Track 2 input |
| `paths.*_db`, `paths.*_csv` | under `data/` | Generated outputs |
| `feature_specs` | `features` | Directory of feature YAML files |
| `label.horizon_days` | `90` | Churn = no order in the next N days |
| `rec.seed` | `42` | Seed for splits, feature selection and models |
| `rec.weights` | view 1, addtocart 3, transaction 5 | Implicit-feedback weights |
| `rec.test_cutoff_quantile` | `0.8` | Last 20% of the timeline is the test window |
| `rec.top_k` | `10` | K for Recall/NDCG/MAP@K and serving |
| `rec.candidates.covis_top_n` / `popularity_top_m` | `50` / `50` | Candidates per user |
| `rec.ranker.primary_metric` | `ndcg@10` | Leaderboard sort key |
| `rec.ranker.feature_select_k` | `3` | Features kept by SelectKBest |
| `rec.ranker.holdout_user_frac` | `0.3` | Users held out to score the leaderboard |
| `rec.ranker.models` | 7 models | Baselines, sklearn models and `custom_mlp` |

Feature spec files require `feature_group`, `entity`, `source_table` and `features`; each feature needs `name`, `aggregation` and `column`.

## Deployment (AWS mapping)

There is no Docker, Kubernetes or CI configuration in this repo; everything runs locally. The two Claude Code skills under `.claude/skills/` document how each local stage maps to AWS managed services and include read-only preflight scripts:

| Local stage | AWS counterpart (documented) |
| --- | --- |
| `landing.db` | S3 raw zone |
| `warehouse.py` / `warehouse.db` | AWS Glue / EMR Serverless (PySpark), Glue Data Catalog, Athena |
| `validate.py` | Glue Data Quality |
| `feature_store.db` | SageMaker Feature Store (offline store) |
| Recommender leaderboard | SageMaker Autopilot, or built-in algorithms (Factorization Machines, XGBoost, Linear Learner, kNN) |
| `serve.py` | SageMaker endpoint behind API Gateway |

The preflight scripts refuse any operation that is not `list-`, `describe-`, `get-`, `lookup-` or `search`, so they never create or bill for resources. Their default region is `ap-south-1`; pass `--region` to change it.

## Troubleshooting / Notes

- **Encoding**: the source CSVs are Latin-1, not UTF-8. Keep `encoding="latin-1"` if you change the loaders.
- **Run stages in order**: individual stages assume earlier stages have already written their databases; use `all` when in doubt.
- **ValidationError**: the pipeline is fail-closed. Messages such as `warehouse: null/unparseable order_date` or `features: late_delivery_rate outside [0,1]` point at the offending data or spec.
- **Determinism**: avoid wall-clock time, unseeded randomness and unstable sorts in new code; `tests/test_determinism.py` will catch regressions.
- **Sample-size caveat**: the recommender runs on a 150k-event sample, so leaderboard results are indicative only and will differ on the full dataset.
- **Time-based split**: the recommender split is by time and by user group, never random, to avoid leakage.
- The full RetailRocket raw files are large and intentionally gitignored.

## Credits

- Recommender data: the public **RetailRocket** ecommerce dataset (sampled in `dataset/recommendation_system/sample/`).
- Model-comparison workflow inspired by PyCaret's `compare_models`, implemented with scikit-learn.
