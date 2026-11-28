#!/usr/bin/env python3
"""READ-ONLY AWS preflight for the feature-pipeline PoC.

Runs ONLY describe/list/get commands and refuses anything else. It never
creates, starts, modifies, or deletes any resource — safe to run anytime.

    python preflight_check.py [--region ap-south-1]
"""
import argparse
import json
import shutil
import subprocess
import sys

READ_ONLY_PREFIXES = ("list-", "describe-", "get-", "lookup-", "search")

# (label, service, operation, json-key-to-count)
CHECKS = [
    ("Caller identity",      "sts",            "get-caller-identity",     None),
    ("SageMaker domains",    "sagemaker",      "list-domains",            "Domains"),
    ("Feature groups",       "sagemaker",      "list-feature-groups",     "FeatureGroupSummaries"),
    ("S3 buckets",           "s3api",          "list-buckets",            "Buckets"),
    ("Glue databases",       "glue",           "get-databases",           "DatabaseList"),
    ("Athena workgroups",    "athena",         "list-work-groups",        "WorkGroups"),
    ("EMR Serverless apps",  "emr-serverless", "list-applications",       "applications"),
    ("Bedrock FM access",    "bedrock",        "list-foundation-models",  "modelSummaries"),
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

    print(f"READ-ONLY AWS preflight - region {args.region}")
    print("(lists/describes only; no resource is created, started, or changed)\n")
    print(f"{'CHECK':<22}{'STATUS':<12}DETAIL")
    print("-" * 72)

    for label, service, operation, key in CHECKS:
        status, payload = _run(service, operation, args.region)
        detail = _summarize(payload, key, operation) if status == "OK" else payload
        print(f"{label:<22}{status:<12}{detail}")

    print("\nTo PROVISION anything, see references/aws_architecture.md "
          "(manual + billable). This script will not do it for you.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
