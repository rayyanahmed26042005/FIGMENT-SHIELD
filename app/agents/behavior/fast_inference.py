"""
FIGMENT Behavior Agent — Zero-Copy Inference Fast Path.

The trained Behavior v1.2 artifact is a 200-tree Isolation Forest. Calling
``IsolationForest.decision_function`` on a *single* row is dominated by
per-call scaffolding rather than tree traversal: input revalidation, chunked
score dispatch, and — on scikit-learn < 1.4 — the construction of one scipy
sparse ``decision_path`` matrix per tree. Measured on a single row that
scaffolding costs ~99 ms, which blows the middleware's 10 ms latency budget.

This module re-implements the *inference arithmetic* of the already-fitted
artifacts using precomputed lookup tables. Nothing here trains, refits,
mutates, or rewrites a model file — the estimators are read once and only
their existing attributes are consulted. Scores are bit-comparable to
scikit-learn's own output (see ``tests/test_fast_inference_parity.py``, which
asserts equality to within 1e-9 against the library implementation).

Three hot-path components are specialised:

``FastOneHotEncoder``   Replaces ``OneHotEncoder.transform`` + the pandas
                        DataFrame that had to be built to feed it, with a
                        dict lookup per categorical column.
``FastStandardScaler``  Replaces ``StandardScaler.transform`` with an inline
                        ``(x - mean) / scale``.
``FastIsolationForest`` Replaces ``decision_function`` with a per-tree
                        ``tree_.apply`` into precomputed depth tables.

Every component validates that the fitted object it was handed matches the
configuration it knows how to reproduce. When it does not, ``supported`` is
False and the caller transparently falls back to the scikit-learn objects, so
an unexpected artifact degrades latency rather than correctness.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from app.utils.logger import get_logger

logger = get_logger(__name__)


def average_path_length(n_samples_leaf: np.ndarray) -> np.ndarray:
    """Expected path length of an unsuccessful BST search over ``n`` points.

    A vectorised transcription of ``sklearn.ensemble._iforest._average_path_length``
    with the ``check_array`` call removed. The three branches (<=1, ==2, else)
    and the harmonic-number approximation are identical, so the returned
    values match scikit-learn exactly.
    """
    n = np.asarray(n_samples_leaf, dtype=np.float64)
    out = np.zeros_like(n)

    mask_1 = n <= 1.0
    mask_2 = n == 2.0
    rest = ~(mask_1 | mask_2)

    out[mask_1] = 0.0
    out[mask_2] = 1.0
    out[rest] = (
        2.0 * (np.log(n[rest] - 1.0) + np.euler_gamma)
        - 2.0 * (n[rest] - 1.0) / n[rest]
    )
    return out


def _node_depths(tree_) -> np.ndarray:
    """Return the 1-based depth of every node, matching ``Tree.compute_node_depths``.

    scikit-learn >= 1.3 exposes ``compute_node_depths`` natively; for older
    builds the same array is derived from the child pointers. Root depth is 1
    in both cases, which is why callers subtract 1.0 later.
    """
    compute = getattr(tree_, "compute_node_depths", None)
    if compute is not None:
        try:
            return np.ravel(compute()).astype(np.float64)
        except Exception:  # pragma: no cover - defensive, older C layouts
            pass

    left = tree_.children_left
    right = tree_.children_right
    depths = np.zeros(tree_.node_count, dtype=np.float64)
    depths[0] = 1.0
    stack = [0]
    while stack:
        node = stack.pop()
        depth = depths[node]
        for child in (left[node], right[node]):
            if child != -1:
                depths[child] = depth + 1.0
                stack.append(child)
    return depths


class FastOneHotEncoder:
    """Reproduces a fitted ``OneHotEncoder.transform`` via dict lookups.

    Only the configuration the Behavior artifact actually uses is accepted:
    no dropped categories, dense output, and unknown categories encoded as an
    all-zero block. Anything else marks the encoder unsupported.
    """

    def __init__(self, encoder: Any):
        self.supported = False
        self._lookups: List[Dict[str, int]] = []
        self._offsets: List[int] = []
        self.width = 0

        categories = getattr(encoder, "categories_", None)
        if categories is None:
            return
        if getattr(encoder, "drop_idx_", None) is not None:
            logger.info("Behavior encoder drops categories; using scikit-learn transform.")
            return
        if getattr(encoder, "handle_unknown", "error") != "ignore":
            logger.info("Behavior encoder is not handle_unknown='ignore'; using scikit-learn transform.")
            return

        offset = 0
        for cats in categories:
            self._lookups.append({str(value): idx for idx, value in enumerate(cats)})
            self._offsets.append(offset)
            offset += len(cats)

        self.width = offset
        self.supported = True

    def transform_row(self, values: Sequence[str]) -> np.ndarray:
        """One-hot a single row of already-stringified categorical values."""
        row = np.zeros(self.width, dtype=np.float64)
        for value, lookup, offset in zip(values, self._lookups, self._offsets):
            index = lookup.get(value)
            if index is not None:
                row[offset + index] = 1.0
            # Unknown category -> all-zero block, matching handle_unknown='ignore'.
        return row


class FastStandardScaler:
    """Reproduces a fitted ``StandardScaler.transform`` as inline arithmetic."""

    def __init__(self, scaler: Any):
        self.supported = False
        self._mean: Optional[np.ndarray] = None
        self._scale: Optional[np.ndarray] = None

        n_features = getattr(scaler, "n_features_in_", None)
        if n_features is None:
            return

        mean = getattr(scaler, "mean_", None)
        scale = getattr(scaler, "scale_", None)
        self._mean = np.zeros(n_features) if mean is None else np.asarray(mean, dtype=np.float64)
        self._scale = np.ones(n_features) if scale is None else np.asarray(scale, dtype=np.float64)
        # StandardScaler already guarantees no zero entries in scale_, but a
        # hand-edited artifact should not produce a divide-by-zero.
        self._scale = np.where(self._scale == 0.0, 1.0, self._scale)
        self.n_features = int(n_features)
        self.supported = True

    def transform_row(self, row: np.ndarray) -> np.ndarray:
        return (row - self._mean) / self._scale


class FastIsolationForest:
    """Reproduces a fitted ``IsolationForest.decision_function`` from lookup tables.

    For every tree we precompute, per node, the quantity scikit-learn adds up
    at scoring time::

        node_depth(node) + average_path_length(n_node_samples[node]) - 1.0

    Scoring a row then costs one ``tree_.apply`` per tree plus an array
    gather, instead of building a sparse decision-path matrix per tree.
    """

    def __init__(self, model: Any):
        self.supported = False
        self._tables: List[np.ndarray] = []
        self._feature_subsets: List[Optional[np.ndarray]] = []
        self._subsample_features = False
        self._denominator = 1.0
        self._offset = 0.0

        estimators = getattr(model, "estimators_", None)
        if not estimators:
            return

        try:
            max_samples = getattr(model, "_max_samples", None)
            if max_samples is None:
                max_samples = getattr(model, "max_samples_")
            self._offset = float(getattr(model, "offset_", 0.0))

            features_per_tree = getattr(model, "estimators_features_", None) or []
            # scikit-learn decides this by comparing the number of features
            # actually drawn per tree against the input width; mirror that
            # rather than re-deriving it from the ``max_features`` parameter.
            n_features_in = int(getattr(model, "n_features_in_", 0) or 0)
            max_features_fitted = getattr(model, "_max_features", None)
            if max_features_fitted is not None and n_features_in:
                self._subsample_features = int(max_features_fitted) != n_features_in
            else:  # pragma: no cover - very old artifacts
                self._subsample_features = float(getattr(model, "max_features", 1.0)) != 1.0

            for index, estimator in enumerate(estimators):
                tree_ = estimator.tree_
                depths = _node_depths(tree_)
                correction = average_path_length(tree_.n_node_samples)
                self._tables.append(depths + correction - 1.0)

                subset = None
                if self._subsample_features and index < len(features_per_tree):
                    subset = np.asarray(features_per_tree[index], dtype=np.intp)
                self._feature_subsets.append(subset)

            self._denominator = float(
                len(estimators) * average_path_length(np.array([max_samples]))[0]
            )
        except Exception as exc:  # pragma: no cover - unexpected artifact layout
            logger.warning("Could not build fast Isolation Forest tables (%s); using scikit-learn.", exc)
            return

        self._estimators = estimators
        self.supported = self._denominator != 0.0

    def decision_function_row(self, row: np.ndarray) -> float:
        """Score one row. Equals ``model.decision_function([row])[0]``."""
        X = np.ascontiguousarray(row.reshape(1, -1), dtype=np.float32)

        depth_total = 0.0
        for estimator, table, subset in zip(self._estimators, self._tables, self._feature_subsets):
            X_subset = X[:, subset] if subset is not None else X
            leaf = estimator.tree_.apply(X_subset)
            depth_total += table[leaf[0]]

        score = 2.0 ** (-depth_total / self._denominator)
        # score_samples() returns the negated score; decision_function()
        # then shifts it by the fitted contamination offset.
        return float(-score - self._offset)


class BehaviorInferenceEngine:
    """Bundles the three fast components for one loaded set of artifacts.

    The engine is cheap to build (a few ms of table precomputation) and is
    rebuilt only when the model registry reports a new generation, so a
    ``POST /api/v1/models/reload`` is picked up without a restart.
    """

    def __init__(self, model: Any, scaler: Any, encoder: Any, generation: int):
        self.generation = generation
        self._model = model
        self._scaler = scaler
        self._encoder = encoder

        self._forest = FastIsolationForest(model)
        self._fast_scaler = FastStandardScaler(scaler)
        self._fast_encoder = FastOneHotEncoder(encoder)

        self.fully_optimized = (
            self._forest.supported
            and self._fast_scaler.supported
            and self._fast_encoder.supported
        )
        if self.fully_optimized:
            logger.info(
                "Behavior fast inference path active (%d trees, %d encoded columns).",
                len(getattr(model, "estimators_", [])), self._fast_encoder.width,
            )
        else:
            logger.warning(
                "Behavior fast inference unavailable (forest=%s scaler=%s encoder=%s); "
                "falling back to scikit-learn transforms.",
                self._forest.supported, self._fast_scaler.supported, self._fast_encoder.supported,
            )

    def decision_score(
        self,
        numeric_values: Sequence[float],
        categorical_values: Sequence[str],
        categorical_names: Sequence[str],
    ) -> float:
        """Return the Isolation Forest decision score for one transaction."""
        if self.fully_optimized:
            encoded = self._fast_encoder.transform_row(categorical_values)
            row = np.concatenate((np.asarray(numeric_values, dtype=np.float64), encoded))
            return self._forest.decision_function_row(self._fast_scaler.transform_row(row))
        return self._sklearn_decision_score(numeric_values, categorical_values, categorical_names)

    def _sklearn_decision_score(
        self,
        numeric_values: Sequence[float],
        categorical_values: Sequence[str],
        categorical_names: Sequence[str],
    ) -> float:
        """Reference path: identical maths, executed entirely by scikit-learn."""
        import pandas as pd

        X_num = np.array([list(numeric_values)], dtype=np.float64)
        frame = pd.DataFrame([dict(zip(categorical_names, categorical_values))])
        X_cat = self._encoder.transform(frame)
        if hasattr(X_cat, "toarray"):
            X_cat = X_cat.toarray()
        X_scaled = self._scaler.transform(np.hstack([X_num, X_cat]))
        return float(self._model.decision_function(X_scaled)[0])
