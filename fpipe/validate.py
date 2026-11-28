"""Fail-closed validation gates (simulates Great Expectations / Glue Data Quality).

Any violation raises ValidationError, which aborts the run — bad data never
reaches the feature store.
"""
import pandas as pd


class ValidationError(Exception):
    pass


def _fail(msg: str):
    raise ValidationError(msg)


def validate_landing(n_rows: int):
    if n_rows <= 0:
        _fail("landing: zero rows ingested")


def validate_warehouse(df: pd.DataFrame):
    if df["customer_id"].isnull().any():
        _fail("warehouse: null customer_id")
    if df["order_id"].isnull().any():
        _fail("warehouse: null order_id")
    if df["order_date"].isnull().any():
        _fail("warehouse: null/unparseable order_date")
    if (df["order_quantity"].fillna(0) < 0).any():
        _fail("warehouse: negative order_quantity")


def validate_spec(spec: dict):
    """Simulates the CI JSON-Schema gate on a feature YAML (G4 in plan.md)."""
    required = {"feature_group", "entity", "source_table", "features"}
    missing = required - set(spec)
    if missing:
        _fail(f"spec missing keys: {missing}")
    for feat in spec["features"]:
        if not {"name", "aggregation", "column"} <= set(feat):
            _fail(f"spec: bad feature entry {feat}")


def validate_features(df: pd.DataFrame, spec: dict):
    ent = spec["entity"]
    if len(df) == 0:
        _fail("features: empty output")
    if df[ent].isnull().any():
        _fail("features: null entity key")
    for col in df.columns:
        if col.endswith("_rate") and df[col].notnull().any():
            bad = int(((df[col] < 0) | (df[col] > 1)).sum())
            if bad:
                _fail(f"features: {col} outside [0,1] in {bad} rows")
    if "recency_days" in df.columns and (df["recency_days"].fillna(0) < 0).any():
        _fail("features: negative recency_days")
