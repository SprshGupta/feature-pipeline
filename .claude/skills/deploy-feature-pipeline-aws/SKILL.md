---
name: deploy-feature-pipeline-aws
description: >
  Map this local deterministic feature pipeline PoC to AWS managed services and
  run READ-ONLY readiness checks. Use when planning the AWS version of the
  feature pipeline, listing which AWS services it uses, or verifying the account
  is ready (SageMaker Feature Store, Glue, Athena, EMR Serverless, S3, Bedrock,
  Step Functions). This skill DESCRIBES and LISTS only — it never creates,
  starts, modifies, or deletes any cloud resource.
---

# Deploy Feature Pipeline on AWS (managed services)

## Operating modes: DEV_MODE (default) vs CLIENT_MODE
This skill runs in one of two modes. **DEV_MODE is the default and is active now.**
- **DEV_MODE (current — development phase):** read-only. Only `list-`/`describe-`/
  `get-`/`lookup-`/`search` calls. Plan, verify readiness, and hand over commands —
  but **never** create/start/put/delete. Nothing bills.
- **CLIENT_MODE (later — per client engagement):** the same skill is authorized to
  **execute** the billable path in `references/aws_architecture.md` end-to-end
  (S3 → Glue/EMR → Athena → Feature Store). It activates **only** when the user
  explicitly says "CLIENT_MODE" (or equivalent) for a named client. Before any
  billable action, state the cost, get explicit confirmation, and give the teardown
  command.

**Never switch to CLIENT_MODE on your own initiative.** If mode is unstated, you
are in DEV_MODE.

## ⛔ Hard guardrails (DEV_MODE — the current default)
- **VIEW/DESCRIBE ONLY.** You may run `aws` commands whose operation starts with
  `list-`, `describe-`, `get-`, `lookup-`, or `search`. Nothing else.
- **NEVER** run `create-*`, `start-*`, `run-*`, `put-*`, `update-*`, `delete-*`,
  `terminate-*`, `invoke-*`, or any command that provisions or mutates state.
  These cost money and are forbidden in DEV_MODE.
- If asked to actually deploy, **stop and hand the user the manual commands** in
  `references/aws_architecture.md` with a cost warning — do not execute them unless
  the user has explicitly put you in CLIENT_MODE for this client.

## What this pipeline maps to on AWS (managed services only)

| Local (SQLite PoC) | Diagram box | AWS managed service |
|---|---|---|
| `dataset/*.csv` dump | Connectors / ingestion | **S3** (raw landing) + **Glue crawler** (catalog) |
| `landing.db` | MinIO raw data lake | **Amazon S3** + **Glue Data Catalog** |
| `warehouse.py` standardize | AI-Harness + PySpark | **AWS Glue** / **EMR Serverless** (PySpark); **Bedrock** for schema-mapping ambiguity |
| `warehouse.db` (SQL) | Trino + Postgres warehouse | **Amazon Athena** (serverless Trino over S3) |
| `compiler.py` + `features/*.yaml` | ETL & feature selection | **SageMaker Processing** / Glue job compiled from the YAML |
| `validate.py` gates | cleaning/validation | **Glue Data Quality** / SageMaker Processing check |
| `feature_store.db` | feature store | **SageMaker Feature Store** (offline on S3+Glue; online optional) |
| `training.py` PIT join | data ready for training | **Athena** PIT query → **SageMaker Training** |
| `run.py` orchestrator | the DAG | **SageMaker Pipelines** / **Step Functions** (+ EventBridge schedule) |
| determinism hash | reproducibility | **SageMaker lineage** + S3 versioning + Glue snapshots |
| (phase 2) serving | inference endpoint | **SageMaker Endpoint** + **API Gateway** |

Region for this account: **ap-south-1**. Auth is via the existing
`feature-pipeline-devs` IAM group.

## Procedure

1. **Run the read-only preflight** to see what already exists and whether the
   account is ready (this only lists/describes):
   ```
   python .claude/skills/deploy-feature-pipeline-aws/scripts/preflight_check.py
   ```
2. **Report** the readiness table to the user: identity, SageMaker domain,
   existing feature groups, buckets, Glue databases, Athena workgroups, EMR
   Serverless apps, Bedrock model access.
3. **Map gaps to the plan** in `references/aws_architecture.md` and tell the user
   exactly which managed service each step needs — but present provisioning
   commands as *text to review*, never run them.
4. If the user insists on deploying, restate the cost/guardrail note and let
   them run the commands themselves.

## Output expectations
- A readiness summary + the service mapping above.
- A clear statement that **nothing was created or started** and that compute
  (SageMaker apps, EMR, endpoints) only bills once the user provisions it.
