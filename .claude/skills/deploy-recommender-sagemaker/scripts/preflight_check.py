#!/usr/bin/env python3
"""READ-ONLY AWS preflight for the SageMaker Factorization Machines recommender.

Runs ONLY list/describe/get commands and refuses anything else. It never starts
a training job, creates a model/endpoint, uploads data, or deletes anything.

    python preflight_check.py [--region ap-south-1]
"""
import argparse
import json
import shutil
import subprocess
import sys

READ_ONLY_PREFIXES = ("list-", "describe-", "get-")

# (label, service, operation, json-key-to-count)
CHECKS = [
    ("Caller identity",    "sts",        "get-caller-identity",     None),
    ("SageMaker domains",  "sagemaker",  "list-domains",            "Domains"),
    ("Training jobs",      "sagemaker",  "list-training-jobs",      "TrainingJobSummaries"),
    ("AutoML jobs",        "sagemaker",  "list-auto-ml-jobs",       "AutoMLJobSummaries"),
    ("Models",             "sagemaker",  "list-models",             "Models"),
    ("Endpoints",          "sagemaker",  "list-endpoints",          "Endpoints"),
    ("Feature groups",     "sagemaker",  "list-feature-groups",     "FeatureGroupSummaries"),
    ("S3 buckets",         "s3api",      "list-buckets",            "Buckets"),
]


def _is_read_only(operation: str) -> bool:
    return operation.startswith(READ_ONLY_PREFIXES)


def _run(service: str, operation: str, region: str):
    if not _is_read_only(operation):
        return "BLOCKED", "non-read-only operation refused"
    cmd = ["aws", service, operation, "--region", region, "--output", "json"]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except Exception as e:  # noqa: BLE001
        return "ERROR", str(e)
    if p.returncode != 0:
        tail = (p.stderr or "").strip().splitlines()
        return "DENIED/ERR", (tail[-1] if tail else "")[:80]
    return "OK", p.stdout


def _summarize(stdout: str, key, operation: str) -> str:
    try:
        d = json.loads(stdout)
    except Exception:  # noqa: BLE001
        return ""
    if operation == "get-caller-identity":
        return d.get("Arn", "")
    if key and isinstance(d.get(key), list):
        return f"{len(d[key])} found"
    return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", default="ap-south-1")
    args = ap.parse_args()

    if not shutil.which("aws"):
        print("ERROR: aws CLI not found on PATH.")
        return 1

    print(f"READ-ONLY recommender model-selection preflight - region {args.region}")
    print("(lists/describes only; nothing is trained, created, or changed)\n")
    print(f"{'CHECK':<20}{'STATUS':<12}DETAIL")
    print("-" * 70)
    for label, service, operation, key in CHECKS:
        status, payload = _run(service, operation, args.region)
        detail = _summarize(payload, key, operation) if status == "OK" else payload
        print(f"{label:<20}{status:<12}{detail}")
    print("\nTo TRAIN/DEPLOY (billable), see references/model-selection.md. "
          "This script will not do it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
