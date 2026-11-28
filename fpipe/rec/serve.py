"""Stage C — serving/inference: write top-N recommendations using the champion.

Local stand-in for a SageMaker endpoint: scores every user's candidates with the
champion model and writes `data/recommendations.csv` (user_id -> ranked items).
"""
import pandas as pd
from .registry import get_models, BASELINE_SCORERS


def serve_recommendations(cfg: dict, dataset: pd.DataFrame, champion: str, feats: list[str]) -> int:
    seed = int(cfg["rec"]["seed"])
    k = int(cfg["rec"]["top_k"])

    if champion in BASELINE_SCORERS:
        scored = dataset.assign(score=dataset[BASELINE_SCORERS[champion]])
    else:
        est = get_models(seed)[champion]().fit(dataset[feats].values, dataset["label"].values)
        scored = dataset.assign(score=est.predict_proba(dataset[feats].values)[:, 1])

    top = (
        scored.sort_values(["user_id", "score", "item_id"], ascending=[True, False, True])
        .groupby("user_id").head(k)
    )
    out = (
        top.groupby("user_id")["item_id"].apply(lambda s: " ".join(s))
        .reset_index().rename(columns={"item_id": "top_items"})
        .sort_values("user_id").reset_index(drop=True)
    )
    out.to_csv(cfg["paths"]["recommendations_csv"], index=False)
    return len(out)
