# CLAUDE.md

Guidance for Claude Code when working in this repository.

## Overview

A **minimum, deterministic** PoC that simulates an ecommerce feature-pipeline +
ML stack locally with **Python + SQLite**, and maps 1:1 onto **AWS managed
services** via **read-only** Claude skills. Two tracks share the same infra:

- **Feature pipeline** (`fpipe/`): CSV -> landing -> warehouse -> YAML-compiled
  features -> feature store -> point-in-time churn training set.
- **Recommender** (`fpipe/rec/`): RetailRocket interactions -> time split ->
  candidate generation -> **model-selection leaderboard** -> champion -> serve.

Full lifecycle covered: `ingestion -> transformation -> feature selection ->
model selection -> training -> serving`.

## Commands

```bash
pip install -r requirements.txt

# feature pipeline
python -m fpipe.run all          # landing->warehouse->features->store->training_set.csv
python -m fpipe.run hash         # + determinism hashes

# recommender
python -m fpipe.rec.run all          # interactions->candidates->leaderboard->serve top-N
python -m fpipe.rec.run leaderboard  # model comparison + champion only
python -m fpipe.rec.run eval         # quick popularity vs covisitation baselines

python -m pytest -q              # end-to-end + determinism gates (both tracks)

# AWS (READ-ONLY planning; never provisions)
python .claude/skills/deploy-feature-pipeline-aws/scripts/preflight_check.py
python .claude/skills/deploy-recommender-sagemaker/scripts/preflight_check.py
```

## Architecture

Config-driven. `config/pipeline.yaml` is the single source of truth (paths,
`logical_date`, label horizon, recommender + ranker params); `fpipe/config.py`
resolves all paths relative to the repo root so scripts run from any CWD.

- `fpipe/{landing,warehouse,compiler,features,feature_store,training}.py` — the
  feature-pipeline stages; `compiler.py` turns `features/*.yaml` into SQL.
- `fpipe/rec/{interactions,models,ranking_dataset,registry,custom_models,compare,
  serve,evaluate}.py` — the recommender; `compare.py` is the PyCaret-style
  leaderboard, `registry.py`+`custom_models.py` make models swappable.
- `validate.py` — fail-closed data-quality gates.
- `.claude/skills/` — two read-only AWS-mapping skills (feature pipeline; recommender).

## Operating modes: DEV_MODE (default) vs CLIENT_MODE

The AWS skills are **phase-gated**, not permanently read-only:

- **DEV_MODE (default, active now — development phase):** skills are read-only
  (`list`/`describe`/`get`). They plan, verify readiness, and map local → AWS, but
  never create/start/train/deploy/delete. Nothing bills. All model work happens
  locally (`fpipe/` + `fpipe/rec/`).
- **CLIENT_MODE (later — per client engagement):** the same skills are authorized to
  **execute** the billable path end-to-end for a client — ingestion → features →
  model selection → **champion checkpoint → Model Registry → live Serverless
  Endpoint → API URL**. Activates **only** on explicit user instruction for a named
  client; cost stated and confirmed before any billable action; teardown given.

**Default to DEV_MODE. Never self-escalate to CLIENT_MODE.** Before the first
CLIENT_MODE run, two hooks must be added (intentionally absent today): persist the
champion as a checkpoint artifact, and wire the AWS `create-*` train/deploy calls.

## Critical facts (do not regress these)

- **Deterministic by contract.** Same input + same code => byte-identical output.
  Windows are computed from `logical_date`/time quantile, **never wall-clock**;
  all sklearn models + splits + feature selection use `rec.seed`; sorts are
  stable with `item_id` tie-breaks. `test_determinism.py` and the rec determinism
  test enforce this — keep them green.
- **No cloud mutation, ever.** The skills are **describe/list/get only**. Never
  add `create-*`/`start-*`/`run-*`/`put-*`/`delete-*`/`invoke-*` to a skill or
  script. Training/endpoints are the user's explicit, manual, confirmed action.
- **Minimal deps — sklearn only.** Model selection uses scikit-learn (incl.
  `MLPClassifier` as the "custom NN"). Do **not** add xgboost/torch/keras.
- **Source CSVs are latin-1**, not UTF-8 (`landing.py` / event loaders).
- **Point-in-time correctness.** Features are "as of" a date; labels come strictly
  from the future window. Recommender uses a **time-based, user-grouped** split —
  never random — or metrics leak.
- **Recommender is two-stage.** Candidate generation (covisitation/popularity) ->
  ranker (any model in the registry). The champion is chosen by the leaderboard's
  `primary_metric`; serving uses the champion.
- **Big data stays out of git.** `data/` and the full RetailRocket CSVs are
  gitignored; only `dataset/recommendation_system/sample/` is committed.
