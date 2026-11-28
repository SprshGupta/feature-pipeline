"""Stage B — PyCaret-style model comparison for the ranker.

Trains every configured model on a user-grouped train split, scores a held-out
set of users, and ranks them on the same offline ranking metrics. The top row is
the **champion** and is what serving uses. Baselines (popularity, covisitation)
compete in the same table, so you can see at a glance whether an ML model is
actually worth it.
"""
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit
from sklearn.feature_selection import SelectKBest, mutual_info_classif
from sklearn.metrics import roc_auc_score

from .evaluate import _ndcg, _ap
from .registry import get_models, BASELINE_SCORERS
from .ranking_dataset import FEATURES


def _rank_metrics(scored: pd.DataFrame, k: int) -> dict:
    """Per-user ranking metrics over (user_id, item_id, label, score)."""
    rec, prec, ap, ndcg = [], [], [], []
    for _, g in scored.groupby("user_id"):
        g = g.sort_values(["score", "item_id"], ascending=[False, True])
        truth = set(g.loc[g["label"] == 1, "item_id"])
        if not truth:
            continue
        recs = g["item_id"].head(k).tolist()
        inter = len(set(recs) & truth)
        rec.append(inter / len(truth))
        prec.append(inter / k)
        ap.append(_ap(recs, truth, k))
        ndcg.append(_ndcg(recs, truth, k))
    f = lambda xs: round(float(np.mean(xs)), 4) if xs else 0.0
    return {"users": len(ndcg), "recall": f(rec), "precision": f(prec), "map": f(ap), "ndcg": f(ndcg)}


def _select_features(train_df, seed, k):
    y = train_df["label"].values
    if k >= len(FEATURES) or y.sum() == 0 or y.sum() == len(y):
        return FEATURES
    sel = SelectKBest(
        lambda X, yy: mutual_info_classif(X, yy, random_state=seed), k=k
    ).fit(train_df[FEATURES].values, y)
    return [f for f, keep in zip(FEATURES, sel.get_support()) if keep]


def compare_models(cfg: dict, dataset: pd.DataFrame):
    """Return (leaderboard_df, champion_name, selected_features)."""
    rc = cfg["rec"]
    seed = int(rc["seed"])
    metric, k = rc["ranker"]["primary_metric"].split("@")
    k = int(k)

    gss = GroupShuffleSplit(n_splits=1, test_size=float(rc["ranker"]["holdout_user_frac"]), random_state=seed)
    tr_idx, ho_idx = next(gss.split(dataset, dataset["label"], dataset["user_id"]))
    train_df, hold_df = dataset.iloc[tr_idx], dataset.iloc[ho_idx]

    feats = _select_features(train_df, seed, int(rc["ranker"]["feature_select_k"]))
    ytr = train_df["label"].values
    models = get_models(seed)

    rows = []
    for name in rc["ranker"]["models"]:
        if name in BASELINE_SCORERS:                      # heuristic baseline
            scored = hold_df.assign(score=hold_df[BASELINE_SCORERS[name]])
            rows.append({"model": name, "type": "baseline", "auc": None,
                         **_rank_metrics(scored, k)})
        elif name in models and ytr.sum() > 0:            # ML ranker
            est = models[name]().fit(train_df[feats].values, ytr)
            proba = est.predict_proba(hold_df[feats].values)[:, 1]
            yho = hold_df["label"].values
            auc = round(float(roc_auc_score(yho, proba)), 4) if len(set(yho)) > 1 else None
            rows.append({"model": name, "type": "ml", "auc": auc,
                         **_rank_metrics(hold_df.assign(score=proba), k)})

    cols = ["model", "type", "auc", "users", "recall", "precision", "map", "ndcg"]
    if not rows:  # no baselines configured and no positives to train on
        return pd.DataFrame(columns=cols), None, feats

    lb = pd.DataFrame(rows).sort_values([metric, "model"], ascending=[False, True]).reset_index(drop=True)
    champion = lb.iloc[0]["model"]
    return lb, champion, feats
