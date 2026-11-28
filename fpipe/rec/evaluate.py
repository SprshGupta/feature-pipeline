"""Offline evaluation with ranking metrics that actually matter for recommenders:
Recall@K, Precision@K, MAP@K, NDCG@K, plus catalog coverage. Popularity is the
baseline co-visitation must beat.
"""
import numpy as np
import pandas as pd

from .models import popularity, user_histories, covisitation_matrix, recommend_covis


def _ndcg(recs: list[str], truth: set, k: int) -> float:
    dcg = sum(1.0 / np.log2(i + 2) for i, it in enumerate(recs[:k]) if it in truth)
    idcg = sum(1.0 / np.log2(i + 2) for i in range(min(len(truth), k)))
    return dcg / idcg if idcg > 0 else 0.0


def _ap(recs: list[str], truth: set, k: int) -> float:
    hits, score = 0, 0.0
    for i, it in enumerate(recs[:k]):
        if it in truth:
            hits += 1
            score += hits / (i + 1)
    return score / min(len(truth), k) if truth else 0.0


def evaluate(cfg: dict, interactions: pd.DataFrame) -> dict:
    k = int(cfg["rec"]["top_k"])
    train = interactions[interactions["split"] == "train"]
    test = interactions[interactions["split"] == "test"]

    truth = {u: set(g) for u, g in test.groupby("user_id")["item_id"]}
    hist = user_histories(train)
    pop = popularity(train, k)
    covis = covisitation_matrix(train)
    all_items = set(interactions["item_id"].unique())

    results: dict[str, dict] = {}
    for name in ("popularity", "covisitation"):
        rec, prec, ap, ndcg, covered = [], [], [], [], set()
        users = [u for u in sorted(truth) if name == "popularity" or u in hist]
        for u in users:
            t = truth[u]
            seen = set(hist.get(u, {}))
            if name == "popularity":
                recs = [it for it in pop if it not in seen][:k]
            else:
                recs = recommend_covis(covis, hist.get(u, {}), k, seen)
            covered.update(recs)
            inter = len(set(recs) & t)
            rec.append(inter / len(t) if t else 0.0)
            prec.append(inter / k)
            ap.append(_ap(recs, t, k))
            ndcg.append(_ndcg(recs, t, k))

        results[name] = {
            "users_evaluated": len(users),
            f"recall@{k}": round(float(np.mean(rec)) if rec else 0.0, 4),
            f"precision@{k}": round(float(np.mean(prec)) if prec else 0.0, 4),
            f"map@{k}": round(float(np.mean(ap)) if ap else 0.0, 4),
            f"ndcg@{k}": round(float(np.mean(ndcg)) if ndcg else 0.0, 4),
            "coverage": round(len(covered) / len(all_items), 4) if all_items else 0.0,
        }
    return results
