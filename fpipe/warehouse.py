"""Stage 2 — WAREHOUSE: clean + standardize landing -> orders_clean.

Simulates the AI-Harness/Spark standardization + the Athena/Glue warehouse.
Deterministic: fixed date format, stable sort, explicit casts. Fail-closed.
"""
import pandas as pd
from .utils import connect
from .validate import validate_warehouse


def _parse_date(s: pd.Series) -> pd.Series:
    # Source dates are DD-MM-YYYY; coerce bad values to NaT (dropped later).
    return pd.to_datetime(s, format="%d-%m-%Y", errors="coerce")


def run_warehouse(cfg: dict) -> int:
    con_l = connect(cfg["paths"]["landing_db"])
    df = pd.read_sql("SELECT * FROM raw_orders", con_l)
    con_l.close()

    out = pd.DataFrame()
    out["customer_id"] = df["customer_id"].str.strip()
    out["order_id"] = df["order_id"].str.strip()
    out["category_name"] = df["category_name"].fillna("UNKNOWN").str.strip()
    out["customer_segment"] = df["customer_segment"].fillna("UNKNOWN").str.strip()
    out["order_date"] = _parse_date(df["order_date"]).dt.strftime("%Y-%m-%d")
    out["ship_date"] = _parse_date(df["ship_date"]).dt.strftime("%Y-%m-%d")
    for c in ["order_item_discount", "sales_per_order", "order_quantity", "profit_per_order"]:
        out[c] = pd.to_numeric(df[c], errors="coerce")
    out["is_late"] = (df["delivery_status"].str.strip() == "Late delivery").astype(int)

    out = out.dropna(subset=["customer_id", "order_id", "order_date"])
    out = out.sort_values(["customer_id", "order_id", "order_date"]).reset_index(drop=True)

    validate_warehouse(out)  # fail-closed gate

    con = connect(cfg["paths"]["warehouse_db"])
    out.to_sql("orders_clean", con, if_exists="replace", index=False)
    con.commit()
    con.close()
    return len(out)
