# AWS Architecture — Feature Pipeline (managed services)

> ⚠️ **Everything below is REFERENCE ONLY.** These commands create billable
> resources. Do **not** auto-run them. The user runs them manually when ready.
> The skill itself only does read-only `describe`/`list` checks.

## Service-by-service mapping

| Stage | Local module | AWS managed service | Why |
|---|---|---|---|
| Raw landing | `landing.py` | **Amazon S3** (+ **Glue crawler**) | immutable raw lake, cataloged |
| Standardize / Spark | `warehouse.py` | **AWS Glue** or **EMR Serverless** (PySpark) | serverless Spark, no cluster to babysit |
| Schema-mapping ambiguity | (the "AI Harness") | **Amazon Bedrock** | LLM resolves column→template mapping from Glue metadata |
| Warehouse / SQL | `warehouse.db` | **Amazon Athena** | serverless Trino/Presto over S3 |
| Feature compile | `compiler.py` + `features/*.yaml` | **SageMaker Processing** or Glue job | runs the compiled SQL deterministically |
| Validation gates | `validate.py` | **Glue Data Quality** | fail-closed quality rules |
| Feature store | `feature_store.py` | **SageMaker Feature Store** | offline store on S3+Glue; online optional |
| Training set (PIT) | `training.py` | **Athena** PIT query → **SageMaker Training** | leak-free point-in-time join |
| Orchestration (the DAG) | `run.py` | **SageMaker Pipelines** or **Step Functions** + **EventBridge** | scheduled, data-aware |
| Reproducibility | determinism hash | **S3 versioning** + **Glue/Iceberg snapshots** + **SageMaker lineage** | reproduce any past run |
| Serving (phase 2) | — | **SageMaker Endpoint** + **API Gateway** | REST inference |

## Minimal deployment order (manual, billable — for the user to run)

```bash
# 0. preflight (READ-ONLY, safe — the skill runs this for you)
python scripts/preflight_check.py --region ap-south-1

# 1. S3 raw lake  (billable: storage)
#    aws s3 cp dataset/ecommerce_data.csv s3://<bucket>/raw/ecommerce/

# 2. Glue crawler -> Data Catalog  (billable: crawler runtime)
#    aws glue create-crawler ... ; aws glue start-crawler ...

# 3. Athena: query raw + build warehouse tables  (billable: data scanned)
#    aws athena start-query-execution ...

# 4. Glue / EMR Serverless PySpark standardization job  (billable: DPU/worker time)
#    aws glue create-job ... | aws emr-serverless start-job-run ...

# 5. SageMaker Feature Store feature group  (billable: offline S3; online if enabled)
#    aws sagemaker create-feature-group --feature-group-name customer_features_v1 ...

# 6. SageMaker Pipeline to orchestrate 1-5  (billable: step compute)
#    aws sagemaker create-pipeline ...
```

## IAM
Runs under the existing **`feature-pipeline-devs`** group (account 390844737706,
ap-south-1), which already grants `sagemaker:*`, `glue:*`, EMR, Athena, Bedrock,
and scoped S3. EC2/EKS are read-only by design — not needed here.

## Cost note
Nothing above runs until the user executes it. Prefer the **serverless** options
(Athena, EMR Serverless, SageMaker Serverless) to keep idle cost near zero, and
keep the Feature Store **online store off** until real-time serving is needed.
