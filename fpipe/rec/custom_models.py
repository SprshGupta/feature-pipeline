"""Custom candidate models (the "or a custom model def" option).

Any object implementing `fit(X, y)` and `predict_proba(X)` works. The example is
a small neural net via sklearn's MLPClassifier — a real NN, but no torch/keras,
so deps stay minimal. Add the key to `rec.ranker.models` in config to enter it in
the leaderboard; if it wins, it becomes the champion and is used for serving.
"""
from sklearn.neural_network import MLPClassifier


def register(seed: int) -> dict:
    return {
        "custom_mlp": lambda: MLPClassifier(
            hidden_layer_sizes=(32, 16), max_iter=300, random_state=seed
        ),
        # Add more here, e.g.:
        # "my_svm": lambda: CalibratedClassifierCV(LinearSVC(random_state=seed)),
    }
