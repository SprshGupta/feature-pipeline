# Recommender on AWS — SageMaker Factorization Machines (reference)

> ⚠️ **REFERENCE ONLY — DO NOT AUTO-RUN.** Every step below creates billable
> resources or starts cloud compute. The user has forbidden cloud jobs. Hand
> these to the user to run manually; the skill itself only describes/lists.

## Pipeline (manual, billable)

```
S3 events.csv
   └─(Glue/EMR Serverless)─► interactions (user,item,weight,ts)        [DPU/worker time $]
        └─(SageMaker Processing)─► time split + one-hot(user,item)
             └─ recordIO-protobuf on S3
                  └─(SageMaker Training: factorization-machines)─► model   [instance time $]
                       └─(SageMaker Processing)─► eval Recall@K/NDCG@K
                            └─(SageMaker create-model + endpoint)─► serve   [endpoint $ / hr]
```

## Factorization Machines setup
- **Inputs:** sparse one-hot of `user_id` ⊕ `item_id` (+ optional item side
  features from `item_properties`). Label = interaction weight (regression) or
  click/no-click (binary).
- **Algorithm:** built-in `factorization-machines` (per-region ECR image).
- **Key hyperparameters:** `feature_dim` (total one-hot width), `num_factors`
  (e.g. 64), `predictor_type` (`regressor` or `binary_classifier`), `epochs`.
- **Format:** recordIO-protobuf (`write_spmatrix_to_sparse_tensor`) on S3.

## Reference commands (DO NOT RUN automatically)

```bash
# 0. preflight — READ-ONLY, safe (the skill runs this for you)
python scripts/preflight_check.py --region ap-south-1

# 1. Resolve the FM container image (read-only)
#    aws sagemaker describe-... / sagemaker image URIs via SDK: image_uris.retrieve("factorization-machines", region)

# 2. Build interactions + protobuf  (billable: Glue/EMR + Processing)
#    aws glue start-job-run ...  | aws sagemaker create-processing-job ...

# 3. Train FM  (billable: training instance)
#    aws sagemaker create-training-job \
#      --algorithm-specification TrainingImage=<fm-image>,TrainingInputMode=File \
#      --hyper-parameters feature_dim=<N>,num_factors=64,predictor_type=regressor,epochs=50 ...

# 4. Model + endpoint  (billable: endpoint runs until deleted)
#    aws sagemaker create-model ...
#    aws sagemaker create-endpoint-config ...
#    aws sagemaker create-endpoint ...

# 5. Score  (data-plane)
#    aws sagemaker-runtime invoke-endpoint ...
```

## Offline metrics (match the local PoC)
Recall@K, Precision@K, MAP@K, NDCG@K, coverage — computed in a Processing step
on a **time-based** hold-out (never random). Popularity is the baseline FM must beat.

## IAM / region
`feature-pipeline-devs`, account 390844737706, `ap-south-1`. FM training needs
`sagemaker:CreateTrainingJob` + `iam:PassRole` (present) — but only when the
**user** chooses to run it. Prefer Serverless where possible; delete endpoints
when idle (they bill per hour).
