---
name: deploy-recommender-sagemaker
description: >-
  Take the local two-stage recommender (candidate generation + a model-selection
  leaderboard) to AWS managed services and pick the best model, read-only. Use
  when planning the managed recommender for RetailRocket-style implicit-feedback
  data: interactions -> candidates -> ranking features -> compare multiple models
  (SageMaker Autopilot AutoML, or built-ins FM/XGBoost/Linear Learner/kNN, or a
  custom container) -> champion -> endpoint. DESCRIBE/LIST only — never trains,
  creates, deploys, or deletes anything.
---

# Recommender on AWS — model selection, managed services only (read-only planning)

Goal: **interactions -> candidates -> ranking features -> compare models -> pick
champion -> serve**, mirroring the local `fpipe/rec/` loop, with zero servers.
The winning model is chosen by offline metrics — it is **not** fixed to one
algorithm.

## Operating modes: DEV_MODE (default) vs CLIENT_MODE
This skill runs in one of two modes. **DEV_MODE is the default and is active now.**
- **DEV_MODE (current — development phase):** read-only. Only `list-`/`describe-`/
  `get-` calls. Plan, verify, map, hand over commands — but **never** train, deploy,
  upload, or delete. Nothing bills.
- **CLIENT_MODE (later — per client engagement):** the same skill is authorized to
  **execute** the billable path in `references/` end-to-end: interactions → model
  selection (Autopilot or multi-algo) → **champion checkpoint → Model Registry →
  Serverless Endpoint → API URL**. It activates **only** when the user explicitly
  says "CLIENT_MODE" (or equivalent) for a named client. Before any billable
  action, state the cost, get explicit confirmation, and give the teardown command.

**Never switch to CLIENT_MODE on your own initiative.** If mode is unstated, you
are in DEV_MODE. (Two code hooks are still needed before the first CLIENT_MODE run:
persist the champion as a checkpoint artifact, and wire the `create-*` calls.)

## ⛔ Guardrails (DEV_MODE — the current default)
- Use only `aws` ops starting with `list-`, `describe-`, `get-` while planning.
- **NEVER** start a training/AutoML job, create a model/endpoint, upload data, or
  run any `create-*`/`start-*`/`run-*`/`put-*`/`update-*`/`delete-*`/`invoke-*`.
  Forbidden in DEV_MODE; allowed only under an explicit CLIENT_MODE authorization
  with the cost stated and confirmed first.
- **Cost traps:** real-time endpoints and HPO/AutoML bill while they run. Prefer
  **Serverless Inference** (scale-to-zero); always give the teardown command
  (`delete-endpoint`, `delete-endpoint-config`, `delete-model`).

## The two decisions, up front
1. **How to select the model?**
   - **SageMaker Autopilot (AutoML)** — the AWS analog of PyCaret `compare_models`:
     give it the ranking dataset + target, it trains/evaluates many candidates and
     ranks them. Best when you want the leaderboard done for you.
   - **Manual multi-algorithm compare** — launch built-ins (**Factorization
     Machines**, **XGBoost**, **Linear Learner**, **kNN**) + a **custom container**
     (e.g. the MLP/NN), log metrics to **SageMaker Experiments**, tune with
     **Automatic Model Tuning (HPO)**, pick the champion. Best when you want control.
   - Detail + commands: `references/model-selection.md`. FM specifics:
     `references/sagemaker_fm_architecture.md`.
2. **Region** — `ap-south-1`. Verify algorithm/image availability live before committing.

## Local -> AWS mapping

| Local (`fpipe/rec/`) | AWS managed service |
|---|---|
| `events.csv` -> `interactions` | **S3** + **Glue/EMR Serverless** (build weighted interactions) |
| time split + candidate gen (covis/pop) | **SageMaker Processing** (or Glue) |
| `ranking_dataset.py` (features + labels) | **SageMaker Processing** -> ranking table on S3 |
| feature selection | Processing step (or Autopilot handles it) |
| `compare.py` leaderboard | **SageMaker Autopilot** *or* N **Training jobs** + **Experiments** + **HPO** |
| `registry.py` / `custom_models.py` | built-in algos + **custom/BYO container** for the NN |
| champion pick | best metric in **Experiments** -> **Model Registry** |
| `serve.py` top-N | **SageMaker Serverless Endpoint** (+ API Gateway -> Lambda) |
| `run.py` orchestration | **SageMaker Pipelines** / **Step Functions** + EventBridge |

Region `ap-south-1`; IAM group `feature-pipeline-devs`.
*(Fully-managed end-to-end alternative: Amazon Personalize.)*

## Procedure
1. **Read-only preflight** (lists/describes only — safe):
   ```
   python .claude/skills/deploy-recommender-sagemaker/scripts/preflight_check.py
   ```
2. Report readiness: identity, domain, existing training/AutoML jobs, models,
   endpoints, buckets — all **listed**, none created.
3. Choose AutoML vs manual compare with the user (decision 1) and walk
   `references/model-selection.md`.
4. State explicitly that **nothing was trained, created, or started**, and give the
   cost + teardown note before anything is provisioned.
