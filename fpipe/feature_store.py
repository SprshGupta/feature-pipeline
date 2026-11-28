"""Stage 5 — FEATURE STORE: write feature frames to the offline store (SQLite).

Simulates SageMaker Feature Store's offline store: append-only snapshots keyed
by event_time. Re-running the same logical_date overwrites that snapshot only
(idempotent), so repeated runs produce identical bytes.
"""
import pandas as pd
from .utils import connect, df_hash


def write_feature_store(cfg: dict, results: dict[str, pd.DataFrame]) -> dict[str, str]:
    logical_date = cfg["run"]["logical_date"]
    con = connect(cfg["paths"]["feature_store_db"])
    hashes: dict[str, str] = {}

    for group, df in results.items():
        exists = pd.read_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?", con, params=(group,)
        )
        if not exists.empty:
            con.execute(f"DELETE FROM {group} WHERE event_time = ?", (logical_date,))
            con.commit()

        stored = df.copy()
        stored["write_time"] = "DETERMINISTIC"  # real FS stamps ingest time; fixed here for reproducibility
        stored.to_sql(group, con, if_exists="append", index=False)
        con.commit()

        hashes[group] = df_hash(df)  # hash excludes write_time

    con.close()
    return hashes
