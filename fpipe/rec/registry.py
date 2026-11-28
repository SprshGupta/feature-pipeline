"""Model registry for the ranker leaderboard (PyCaret-style `compare_models`).

Two kinds of candidates compete on the same holdout:
- **baselines** — score candidates directly by one feature (no fitting).
- **ml models** — any estimator with `fit(X, y)` + `predict_proba(X)`.

Add your own in `custom_models.py` (auto-merged here) and list its key under
`rec.ranker.models` in config to include it. Everything is sklearn to keep deps
minimal (no xgboost/torch).
"""
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier

# baseline name -> the feature column used as the ranking score
BASELINE_SCORERS = {
    "popularity": "item_pop",
    "covisitation": "covis_score",
}


def get_models(seed: int) -> dict:
    """name -> factory() returning a fresh estimator (deterministic via seed)."""
    models = {
        "logistic_regression": lambda: LogisticRegression(max_iter=1000, random_state=seed),
        "decision_tree": lambda: DecisionTreeClassifier(random_state=seed),
        "random_forest": lambda: RandomForestClassifier(
            n_estimators=100, random_state=seed, n_jobs=1
        ),
        "gradient_boosting": lambda: GradientBoostingClassifier(random_state=seed),
    }
    try:
        from .custom_models import register  # user-defined plug-ins
        models.update(register(seed))
    except Exception:  # noqa: BLE001 — custom models are optional
        pass
    return models
