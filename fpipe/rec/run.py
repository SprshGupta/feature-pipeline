"""Recommender CLI (local, deterministic — no cloud).

    python -m fpipe.rec.run all          # interactions -> leaderboard -> serve top-N
    python -m fpipe.rec.run leaderboard  # candidate gen -> model comparison (champion)
    python -m fpipe.rec.run eval         # quick popularity vs covisitation baselines
    python -m fpipe.rec.run build        # just interactions + time split

Full loop = ingestion -> transformation -> feature selection -> model selection ->
training -> serving, all on the sample data.
"""
import argparse
import json
import sys

from ..config import load_config
from .interactions import build_interactions
from .evaluate import evaluate
from .ranking_dataset import build_ranking_dataset
from .compare import compare_models
from .serve import serve_recommendations


def _interactions(cfg):
    inter, cutoff = build_interactions(cfg)
    print(f"[interactions] rows={len(inter)} users={inter.user_id.nunique()} "
          f"items={inter.item_id.nunique()} cutoff_ts={cutoff}")
    print(f"[split]        train={(inter.split == 'train').sum()} "
          f"test={(inter.split == 'test').sum()}")
    return inter


def _leaderboard(cfg, inter):
    ds = build_ranking_dataset(cfg, inter)
    print(f"[ranking_data] rows={len(ds)} users={ds.user_id.nunique()} "
          f"positives={int(ds.label.sum())}")
    lb, champion, feats = compare_models(cfg, ds)
    print(f"[features]     selected={feats}")
    print(f"[leaderboard]  (ranked by {cfg['rec']['ranker']['primary_metric']})")
    print(lb.to_string(index=False))
    print(f"CHAMPION={champion}")
    return ds, champion, feats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Recommender with model selection")
    ap.add_argument("stage", choices=["build", "eval", "leaderboard", "serve", "all"])
    ap.add_argument("--config", default=None)
    args = ap.parse_args(argv)
    cfg = load_config(args.config)

    inter = _interactions(cfg)

    if args.stage == "build":
        return 0
    if args.stage == "eval":
        print(json.dumps(evaluate(cfg, inter), indent=2))
        return 0

    ds, champion, feats = _leaderboard(cfg, inter)
    if args.stage in ("serve", "all"):
        n = serve_recommendations(cfg, ds, champion, feats)
        print(f"[serve]        wrote top-{cfg['rec']['top_k']} for {n} users "
              f"-> {cfg['paths']['recommendations_csv']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
