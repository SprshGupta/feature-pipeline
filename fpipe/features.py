"""Stage 4 — BUILD FEATURES: run compiled SQL -> feature frames (one per group)."""
import pandas as pd
from .utils import connect
from .compiler import load_specs, compile_sql
from .validate import validate_spec, validate_features


def run_features(cfg: dict) -> dict[str, pd.DataFrame]:
    specs = load_specs(cfg["feature_specs"])
    logical_date = cfg["run"]["logical_date"]
    con = connect(cfg["paths"]["warehouse_db"])

    results: dict[str, pd.DataFrame] = {}
    for spec in specs:
        validate_spec(spec)  # CI-style gate on the YAML
        df = pd.read_sql(compile_sql(spec), con, params={"ld": logical_date})

        for feat in spec["features"]:
            if feat["name"] in df.columns and "fillna" in feat:
                df[feat["name"]] = df[feat["name"]].fillna(feat["fillna"])

        df.insert(1, "event_time", logical_date)  # point-in-time stamp
        validate_features(df, spec)
        results[spec["feature_group"]] = df

    con.close()
    return results
