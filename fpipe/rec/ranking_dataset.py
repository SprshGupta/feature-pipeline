"""Stage A — candidate generation + supervised ranking dataset.

For every user with history we gather candidate items (co-visitation top-N +
popularity top-M, minus already-seen), attach features, and label each candidate
1 if the user actually interacted with it in the held-out TEST window. This is
the learning-to-rank table the model leaderboard trains/evaluates on. Fully
vectorized and deterministic.
"""
import pandas as pd
from .models import covisitation_matrix

# feature columns handed to the ranker models
FEATURES = ["covis_score", "item_pop", "item_pop_rank", "user_activity", "user_distinct_items"]


def build_ranking_dataset(cfg: dict, interactions: pd.DataFrame) -> pd.DataFrame:
    rc = cfg["rec"]
    top_n = int(rc["candidates"]["covis_top_n"])
    top_m = int(rc["candidates"]["popularity_top_m"])

    train = interactions[interactions["split"] == "train"]
    test = interactions[interactions["split"] == "test"]

    ui = train.groupby(["user_id", "item_id"], as_index=False)["weight"].sum()
    covis = covisitation_matrix(train)

    pop = train.groupby("item_id", as_index=False)["weight"].sum().rename(columns={"weight": "item_pop"})
    pop["item_pop_rank"] = pop["item_pop"].rank(ascending=False, method="min")
    pop_top = (
        pop.sort_values(["item_pop", "item_id"], ascending=[False, True]).head(top_m)["item_id"].tolist()
    )

    # --- co-visitation candidates (vectorized): sum(user_item_weight * covis_score) ---
    if not covis.empty:
        m = ui.merge(covis, left_on="item_id", right_on="item_id_a")
        m["contrib"] = m["weight"] * m["score"]
        covis_cand = (
            m.groupby(["user_id", "item_id_b"], as_index=False)["contrib"].sum()
            .rename(columns={"item_id_b": "item_id", "contrib": "covis_score"})
            .sort_values(["user_id", "covis_score", "item_id"], ascending=[True, False, True])
            .groupby("user_id").head(top_n)
        )
    else:
        covis_cand = pd.DataFrame(columns=["user_id", "item_id", "covis_score"])

    # --- popularity candidates for every active user ---
    users = ui[["user_id"]].drop_duplicates()
    pop_cand = users.merge(pd.DataFrame({"item_id": pop_top}), how="cross")
    pop_cand["covis_score"] = 0.0

    cand = pd.concat([covis_cand, pop_cand], ignore_index=True)
    cand = cand.groupby(["user_id", "item_id"], as_index=False)["covis_score"].max()

    # drop already-seen (train) items
    seen = ui[["user_id", "item_id"]].assign(_seen=1)
    cand = cand.merge(seen, on=["user_id", "item_id"], how="left")
    cand = cand[cand["_seen"].isna()].drop(columns="_seen")

    # only users with a TEST label can be supervised/evaluated
    cand = cand[cand["user_id"].isin(set(test["user_id"].unique()))]

    # user + item features
    uf = ui.groupby("user_id").agg(
        user_activity=("weight", "sum"), user_distinct_items=("item_id", "nunique")
    ).reset_index()
    cand = cand.merge(uf, on="user_id", how="left").merge(pop, on="item_id", how="left")
    cand["item_pop"] = cand["item_pop"].fillna(0.0)
    cand["item_pop_rank"] = cand["item_pop_rank"].fillna(float(len(pop) + 1))

    # label from the held-out test window
    pos = test[["user_id", "item_id"]].drop_duplicates().assign(label=1)
    cand = cand.merge(pos, on=["user_id", "item_id"], how="left")
    cand["label"] = cand["label"].fillna(0).astype(int)

    return cand.sort_values(["user_id", "item_id"]).reset_index(drop=True)
