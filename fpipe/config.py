"""Load run config and resolve all paths against the repo root (CWD-independent)."""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_config(path: str | None = None) -> dict:
    cfg_path = Path(path) if path else ROOT / "config" / "pipeline.yaml"
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    # Resolve all declared paths relative to the repo root so it runs from anywhere.
    for k, v in cfg["paths"].items():
        cfg["paths"][k] = str((ROOT / v).resolve())
    cfg["feature_specs"] = str((ROOT / cfg["feature_specs"]).resolve())

    (ROOT / "data").mkdir(exist_ok=True)
    return cfg
