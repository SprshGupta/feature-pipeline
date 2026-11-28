"""Orchestrator (simulates the Dagster DAG). One command runs the whole pipeline.

    python -m fpipe.run all      # landing -> warehouse -> features -> store -> training
    python -m fpipe.run hash     # same, but print determinism hashes (used by CI test)
    python -m fpipe.run landing  # individual stages (assume prior stages ran)
"""
import argparse
import sys

from .config import load_config
from . import landing, warehouse, features as feat_mod, feature_store, training
from .validate import validate_landing

STAGES = ["landing", "warehouse", "features", "training", "all", "hash"]


def _run_all(cfg: dict) -> dict[str, str]:
    n = landing.run_landing(cfg)
    validate_landing(n)
    print(f"[landing]       raw_rows={n}")

    m = warehouse.run_warehouse(cfg)
    print(f"[warehouse]     clean_rows={m}")

    results = feat_mod.run_features(cfg)
    hashes = feature_store.write_feature_store(cfg, results)
    for g, h in hashes.items():
        print(f"[feature_store] {g} rows={len(results[g])} sha256={h[:16]}...")

    rows, churn = training.build_training_set(cfg)
    print(f"[training]      rows={rows} churn_rate={churn:.3f} -> {cfg['paths']['training_csv']}")
    return hashes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Deterministic feature pipeline PoC")
    ap.add_argument("stage", choices=STAGES)
    ap.add_argument("--config", default=None)
    args = ap.parse_args(argv)
    cfg = load_config(args.config)

    if args.stage in ("all", "hash"):
        hashes = _run_all(cfg)
        if args.stage == "hash":
            print("DETERMINISM_HASHES=" + ";".join(f"{g}:{h}" for g, h in hashes.items()))
        return 0

    if args.stage == "landing":
        print("raw_rows=", landing.run_landing(cfg))
    elif args.stage == "warehouse":
        print("clean_rows=", warehouse.run_warehouse(cfg))
    elif args.stage == "features":
        feature_store.write_feature_store(cfg, feat_mod.run_features(cfg))
        print("features written")
    elif args.stage == "training":
        print("training_set=", training.build_training_set(cfg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
