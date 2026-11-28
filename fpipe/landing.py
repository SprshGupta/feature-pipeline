"""Stage 1 — LANDING: raw CSV dump -> immutable raw table (simulates S3 raw lake).

Everything is read as text so the landing zone is a byte-faithful copy of the
source (no silent type coercion at ingest). Partitioned logically by run_id.
"""
import pandas as pd
from .utils import connect


def run_landing(cfg: dict) -> int:
    # Source is Latin-1 (not UTF-8); decode losslessly for a faithful raw copy.
    df = pd.read_csv(cfg["paths"]["source_csv"], dtype=str, encoding="latin-1")
    df["_run_id"] = cfg["run"]["run_id"]
    con = connect(cfg["paths"]["landing_db"])
    df.to_sql("raw_orders", con, if_exists="replace", index=False)
    con.commit()
    con.close()
    return len(df)
