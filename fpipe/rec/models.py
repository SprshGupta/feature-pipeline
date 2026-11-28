"""Two deterministic recommenders: popularity baseline + co-visitation kNN.

co-visitation: "users who interacted with A also interacted with B". Scores
item pairs by product of their per-user weights, summed across users. To score a
user, aggregate co-visitation from the items in their history. Ties broken by
item_id for determinism.
"""
import pandas as pd


def popularity(train: pd.DataFrame, k: int) -> list[str]:
    pop = (
        train.groupby("item_id")["weight"].sum().reset_index()
        .sort_values(["weight", "item_id"], ascending=[False, True])
    )
    return pop["item_id"].head(k).tolist()


def user_histories(train: pd.DataFrame) -> dict[str, dict[str, int]]:
    """user_id -> {item_id: summed weight} over the train period."""
    hist: dict[str, dict[str, int]] = {}
    agg = train.groupby(["user_id", "item_id"])["weight"].sum()
    for (user, item), wt in agg.items():
        hist.setdefault(user, {})[item] = int(wt)
    return hist


def covisitation_matrix(train: pd.DataFrame) -> pd.DataFrame:
    """Return item-item co-visitation scores: columns item_id_a, item_id_b, score."""
    ui = train.groupby(["user_id", "item_id"], as_index=False)["weight"].sum()
    pairs = ui.merge(ui, on="user_id", suffixes=("_a", "_b"))
    pairs = pairs[pairs["item_id_a"] != pairs["item_id_b"]]
    pairs["score"] = pairs["weight_a"] * pairs["weight_b"]
    return pairs.groupby(["item_id_a", "item_id_b"], as_index=False)["score"].sum()


def recommend_covis(covis: pd.DataFrame, hist_items: dict[str, int], k: int, seen: set) -> list[str]:
    if not hist_items or covis.empty:
        return []
    cand = covis[covis["item_id_a"].isin(hist_items)].copy()
    if cand.empty:
        return []
    cand["contrib"] = cand["score"] * cand["item_id_a"].map(hist_items)
    agg = cand.groupby("item_id_b", as_index=False)["contrib"].sum()
    agg = agg[~agg["item_id_b"].isin(seen)]
    agg = agg.sort_values(["contrib", "item_id_b"], ascending=[False, True])
    return agg["item_id_b"].head(k).tolist()
