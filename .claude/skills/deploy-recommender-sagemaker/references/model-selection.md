# Model selection on AWS (the PyCaret `compare_models` analog)

> ⚠️ **REFERENCE ONLY — DO NOT AUTO-RUN.** Every step trains or serves and is
> billable. Hand to the user; the skill stays describe/list.

The local `fpipe/rec/compare.py` trains N candidate models on a ranking dataset,
ranks them by NDCG@K, and picks a champion. Two managed ways to do the same:

## Route A — SageMaker Autopilot (AutoML, hands-off leaderboard)
Give Autopilot the ranking table (features + `label`) and a target; it builds,
trains, and ranks many candidate pipelines and exposes a leaderboard — the direct
analog of `compare_models`.
- Problem type: `BinaryClassification` (candidate clicked/converted) with metric
  `AUC` or `F1`; re-rank candidates per user by predicted probability offline to
  get NDCG@K (Autopilot optimizes the pointwise metric).
- Inspect candidates: `aws sagemaker list-candidates-for-auto-ml-job` (read-only).
- Champion = best candidate -> register in **Model Registry** -> deploy.
- Reference call (billable, do not auto-run): `create-auto-ml-job-v2`.

## Route B — Manual multi-algorithm compare (full control)
Run several built-ins + a custom container, log to **Experiments**, tune with HPO,
pick the best — matches the local registry exactly:

| Local model | AWS counterpart |
|---|---|
| `covisitation` / `popularity` (baselines) | Processing step scores (no training) |
| `logistic_regression` | **Linear Learner** |
| `gradient_boosting` | **XGBoost** (built-in) |
| `random_forest` / `decision_tree` | **XGBoost** (tree ensemble) or custom script |
| `custom_mlp` (NN) | **custom/BYO container** (or Linear Learner) |
| (recsys-native) | **Factorization Machines** — see `sagemaker_fm_architecture.md` |

Steps (all billable, do not auto-run):
```
# per algorithm:  aws sagemaker create-training-job ...  (-> metrics to Experiments)
# tune:           aws sagemaker create-hyper-parameter-tuning-job ...
# compare:        aws sagemaker search --resource ExperimentTrialComponent ...   (read-only)
# champion:       aws sagemaker create-model-package (Model Registry) ...
```

## Offline metric parity
Compute Recall@K / MAP@K / **NDCG@K** per user in a Processing step on a
**time-based, user-grouped** hold-out (never random), exactly as `compare.py`
does. Popularity + covisitation are the baselines the ML models must beat.

## Champion -> serving
Register the winner in **Model Registry**, deploy to a **Serverless Endpoint**
(scale-to-zero), front with **API Gateway -> Lambda**. Tear down when idle.
