"""Build the weighted interaction log and a leak-free time-based train/test split.

events.csv (view/addtocart/transaction) -> interactions(user_id, item_id,
weight, ts, split). Split is by TIME (not random): the last `test_cutoff_quantile`
of the timeline is held out, so we never train on the future.
"""
import pandas as pd
from ..utils import connect


def build_interactions(cfg: dict):
    df = pd.read_csv(cfg["paths"]["events_csv"])
    weights = cfg["rec"]["weights"]

    df = df[df["event"].isin(weights)].copy()
    out = pd.DataFrame({
        "user_id": df["visitorid"].astype(str),
        "item_id": df["itemid"].astype(str),
        "event": df["event"],
        "weight": df["event"].map(weights).astype(int),
        "ts": df["timestamp"].astype("int64"),
    })
    out = out.sort_values(["ts", "user_id", "item_id"]).reset_index(drop=True)

    cutoff = int(out["ts"].quantile(float(cfg["rec"]["test_cutoff_quantile"])))
    out["split"] = out["ts"].gt(cutoff).map({False: "train", True: "test"})

    con = connect(cfg["paths"]["rec_db"])
    out.to_sql("interactions", con, if_exists="replace", index=False)
    con.commit()
    con.close()
    return out, cutoff
