"""Small helpers: sqlite connections and a deterministic DataFrame hash."""
import hashlib
import sqlite3
import pandas as pd


def connect(db_path: str) -> sqlite3.Connection:
    return sqlite3.connect(db_path)


def df_hash(df: pd.DataFrame, float_round: int = 6) -> str:
    """Order-independent, float-stable sha256 of a DataFrame's contents.

    Used by the determinism gate: same inputs + same code => identical hash.
    """
    d = df.copy()
    d = d[sorted(d.columns)]
    for c in d.columns:
        if pd.api.types.is_float_dtype(d[c]):
            d[c] = d[c].round(float_round)
    d = d.sort_values(by=sorted(d.columns)).reset_index(drop=True)
    return hashlib.sha256(d.to_csv(index=False).encode()).hexdigest()
