"""Stage 3 — COMPILER: feature YAML -> deterministic SQL (no LLM, pure template).

This is the "no-code" surface from plan.md (G4): add a feature = add a YAML
entry. The compiler turns each spec into conditional-aggregation SQL evaluated
"as of" the run's logical_date, so windows never depend on wall-clock time.
"""
import glob
import os
import yaml

# aggregation name -> (column, window-condition) -> SQL expression
AGG = {
    "count": lambda col, cond: f"COUNT(CASE WHEN {cond} THEN {col} END)",
    "count_distinct": lambda col, cond: f"COUNT(DISTINCT CASE WHEN {cond} THEN {col} END)",
    "sum": lambda col, cond: f"COALESCE(SUM(CASE WHEN {cond} THEN {col} END), 0)",
    "avg": lambda col, cond: f"AVG(CASE WHEN {cond} THEN {col} END)",
    "max": lambda col, cond: f"MAX(CASE WHEN {cond} THEN {col} END)",
    "min": lambda col, cond: f"MIN(CASE WHEN {cond} THEN {col} END)",
    # days between logical_date and the most recent event in-window
    "days_since_max": lambda col, cond: (
        f"CAST(julianday(:ld) - julianday(MAX(CASE WHEN {cond} THEN {col} END)) AS INTEGER)"
    ),
}


def load_specs(specs_dir: str) -> list[dict]:
    specs = []
    for p in sorted(glob.glob(os.path.join(specs_dir, "*.yaml"))):
        with open(p, "r", encoding="utf-8") as f:
            specs.append(yaml.safe_load(f))
    return specs


def _window_cond(window_days) -> str:
    wd = int(window_days or 0)
    if wd <= 0:  # 0 / absent = lifetime (everything up to the logical date)
        return "order_date <= :ld"
    return f"(order_date > date(:ld, '-{wd} day') AND order_date <= :ld)"


def compile_sql(spec: dict) -> str:
    entity = spec["entity"]
    cols = [entity]
    for feat in spec["features"]:
        agg = feat["aggregation"]
        if agg not in AGG:
            raise ValueError(f"Unknown aggregation '{agg}' in feature '{feat.get('name')}'")
        expr = AGG[agg](feat["column"], _window_cond(feat.get("window_days", 0)))
        cols.append(f"{expr} AS {feat['name']}")

    return (
        "SELECT " + ",\n       ".join(cols)
        + f"\nFROM {spec['source_table']}"
        + "\nWHERE order_date <= :ld"
        + f"\nGROUP BY {entity}"
        + f"\nORDER BY {entity}"
    )
