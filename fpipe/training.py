"""Stage 6 — TRAINING SET: point-in-time join of features + future-window label.

Demonstrates leak-free supervised data: features are "as of" logical_date, the
churn label is computed STRICTLY from the future window (logical_date, +horizon].
This is the hand-off a data scientist trains from.
"""
import pandas as pd
from .utils import connect


def build_training_set(cfg: dict) -> tuple[int, float]:
    logical_date = cfg["run"]["logical_date"]
    horizon = int(cfg["label"]["horizon_days"])
    label_col = f"churned_next_{horizon}d"

    wcon = connect(cfg["paths"]["warehouse_db"])
    orders = pd.read_sql("SELECT customer_id, order_date FROM orders_clean", wcon)
    wcon.close()

    future_hi = (pd.to_datetime(logical_date) + pd.Timedelta(days=horizon)).strftime("%Y-%m-%d")
    future = orders[(orders["order_date"] > logical_date) & (orders["order_date"] <= future_hi)]
    active_customers = set(future["customer_id"].unique())

    fcon = connect(cfg["paths"]["feature_store_db"])
    feats = pd.read_sql(
        "SELECT * FROM customer_features_v1 WHERE event_time = ?", fcon, params=(logical_date,)
    )
    fcon.close()

    feats = feats.drop(columns=["write_time"], errors="ignore")
    feats[label_col] = (~feats["customer_id"].isin(active_customers)).astype(int)
    feats = feats.sort_values("customer_id").reset_index(drop=True)
    feats.to_csv(cfg["paths"]["training_csv"], index=False)

    return len(feats), float(feats[label_col].mean())
