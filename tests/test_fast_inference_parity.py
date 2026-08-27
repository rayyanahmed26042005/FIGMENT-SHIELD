"""Behavior fast-inference parity and latency tests.

``app/agents/behavior/fast_inference.py`` re-implements the arithmetic of the
already-fitted Behavior v1.2 artifacts using precomputed lookup tables in order
to bring single-row inference from ~99 ms down into the middleware's latency
budget. The optimisation is only legitimate if it is *numerically identical* to
what scikit-learn produces, because the ALLOW/CHALLENGE/BLOCK thresholds are
calibrated against the model's own decision scores.

These tests assert that equality against the library implementation on real
rows drawn from the training dataset, on adversarial edge cases, and on unknown
categorical values — then measure the latency that motivated the change.

Nothing here trains or writes a model. Run with::

    pytest tests/test_fast_inference_parity.py -v -s
"""

from __future__ import annotations

import statistics
import time
from typing import List, Sequence, Tuple

import numpy as np
import pytest

pytestmark = pytest.mark.model

# Absolute tolerance for "identical". Both paths do the same float64 sums in the
# same order, so differences should be exactly 0.0; 1e-9 leaves room only for
# platform-level float formatting, and is ~8 orders of magnitude tighter than
# the 0.30-wide decision band the score is mapped onto.
PARITY_TOLERANCE = 1e-9

# Risk-score parity must be exact: the API rounds to 2 decimals, and a
# threshold sits at an integer boundary.
RISK_SCORE_TOLERANCE = 0.0


def _risk_score(decision_score: float) -> float:
    """Mirror the BehaviorAgent 0..100 mapping so we can compare end results."""
    normalized = (0.15 - decision_score) / 0.30
    return round(float(np.clip(normalized * 100.0, 0.0, 100.0)), 2)


def _load_dataset_rows(
    path, numerical: Sequence[str], categorical: Sequence[str], limit: int
) -> List[Tuple[List[float], List[str]]]:
    """Sample rows from the real behaviour dataset in the artifact's column order."""
    import pandas as pd

    frame = pd.read_csv(path, nrows=limit)
    missing = [c for c in list(numerical) + list(categorical) if c not in frame.columns]
    if missing:
        pytest.skip(f"Dataset is missing artifact columns: {missing}")

    rows = []
    for _, record in frame.iterrows():
        numeric_values = [float(record[name]) for name in numerical]
        categorical_values = [str(record[name]).upper() for name in categorical]
        rows.append((numeric_values, categorical_values))
    return rows


# ── Parity ────────────────────────────────────────────────────


def test_fast_path_is_actually_active(inference_engine):
    """A silent fallback to scikit-learn would make every parity test vacuous."""
    assert inference_engine.fully_optimized, (
        "The fast inference path did not engage for this artifact, so the parity "
        "assertions below would compare scikit-learn against itself. Check the "
        "warnings emitted by BehaviorInferenceEngine for which component opted out."
    )


def test_average_path_length_matches_sklearn():
    """The harmonic-number approximation is transcribed, so verify the transcription."""
    from sklearn.ensemble._iforest import _average_path_length

    from app.agents.behavior.fast_inference import average_path_length

    # Includes the n<=1 and n==2 special cases plus a wide ordinary range.
    samples = np.array([0, 1, 2, 3, 4, 5, 10, 17, 256, 1000, 65536], dtype=np.float64)
    np.testing.assert_allclose(
        average_path_length(samples),
        _average_path_length(samples),
        rtol=0.0,
        atol=0.0,
    )


def test_node_depths_match_sklearn(behavior_artifacts):
    """Precomputed depth tables must equal ``Tree.compute_node_depths()``."""
    from app.agents.behavior.fast_inference import _node_depths

    model = behavior_artifacts[0]
    checked = 0
    for estimator in model.estimators_:
        tree_ = estimator.tree_
        native = getattr(tree_, "compute_node_depths", None)
        if native is None:  # scikit-learn < 1.3: nothing to compare against
            pytest.skip("This scikit-learn build has no Tree.compute_node_depths().")
        expected = np.ravel(native()).astype(np.float64)

        # Force the stack-walk branch so the fallback is covered too, not just
        # the native call the module would normally prefer.
        derived = _node_depths(_NoNativeDepths(tree_))
        np.testing.assert_array_equal(derived, expected)
        checked += 1
        if checked >= 5:
            break
    assert checked > 0, "No estimators were available to check."


class _NoNativeDepths:
    """Proxy exposing a tree's child pointers but hiding ``compute_node_depths``."""

    def __init__(self, tree_):
        self.children_left = tree_.children_left
        self.children_right = tree_.children_right
        self.node_count = tree_.node_count


def test_decision_scores_match_sklearn_on_real_rows(
    inference_engine, feature_contract, behavior_dataset_path
):
    """The headline assertion: identical scores on 500 real training rows."""
    numerical, categorical = feature_contract
    rows = _load_dataset_rows(behavior_dataset_path, numerical, categorical, limit=500)
    assert rows, "No dataset rows were loaded."

    deltas = []
    for numeric_values, categorical_values in rows:
        fast = inference_engine.decision_score(numeric_values, categorical_values, categorical)
        reference = inference_engine._sklearn_decision_score(
            numeric_values, categorical_values, categorical
        )
        deltas.append(abs(fast - reference))
        assert _risk_score(fast) == pytest.approx(
            _risk_score(reference), abs=RISK_SCORE_TOLERANCE
        )

    worst = max(deltas)
    print(f"\n  rows={len(rows)}  max|delta_decision_score|={worst:.3e}  mean={statistics.mean(deltas):.3e}")
    assert worst <= PARITY_TOLERANCE, f"Largest divergence {worst:.3e} exceeds {PARITY_TOLERANCE:.0e}"


def test_decision_scores_match_sklearn_on_edge_cases(inference_engine, feature_contract):
    """Zeros, saturation, negatives and unknown categories must not diverge."""
    numerical, categorical = feature_contract
    width = len(numerical)

    numeric_cases = [
        [0.0] * width,
        [1.0] * width,
        [1e9] * width,
        [-1e9] * width,
        [float(i) for i in range(width)],
        [float("1e-12")] * width,
    ]
    categorical_cases = [
        ["UNKNOWN"] * len(categorical),          # unseen in every column
        ["4G", "UPI_INTENT"][: len(categorical)],
        [""] * len(categorical),                 # empty string, also unseen
        ["wifi", "upi_qr"][: len(categorical)],  # wrong case -> unseen, by design
    ]
    # Pad short categorical cases so every case has the right arity.
    categorical_cases = [
        (values + ["UNKNOWN"] * len(categorical))[: len(categorical)]
        for values in categorical_cases
    ]

    for numeric_values in numeric_cases:
        for categorical_values in categorical_cases:
            fast = inference_engine.decision_score(numeric_values, categorical_values, categorical)
            reference = inference_engine._sklearn_decision_score(
                numeric_values, categorical_values, categorical
            )
            assert fast == pytest.approx(reference, abs=PARITY_TOLERANCE), (
                f"Divergence on numeric={numeric_values[:3]}... "
                f"categorical={categorical_values}: {fast} vs {reference}"
            )


def test_decision_scores_match_full_sklearn_pipeline(
    behavior_artifacts, feature_contract, behavior_dataset_path
):
    """Cross-check against a batched scikit-learn call, not just the row-wise one.

    ``_sklearn_decision_score`` scores one row at a time; scoring the whole
    block at once exercises scikit-learn's chunked path instead, which is the
    code the original implementation actually ran.
    """
    import pandas as pd

    model, scaler, encoder, _ = behavior_artifacts
    numerical, categorical = feature_contract
    rows = _load_dataset_rows(behavior_dataset_path, numerical, categorical, limit=250)

    X_num = np.array([numeric for numeric, _ in rows], dtype=np.float64)
    frame = pd.DataFrame(
        [dict(zip(categorical, values)) for _, values in rows]
    )
    X_cat = encoder.transform(frame)
    if hasattr(X_cat, "toarray"):
        X_cat = X_cat.toarray()
    expected = model.decision_function(scaler.transform(np.hstack([X_num, X_cat])))

    from app.agents.behavior.fast_inference import BehaviorInferenceEngine

    engine = BehaviorInferenceEngine(model, scaler, encoder, generation=0)
    actual = np.array(
        [engine.decision_score(numeric, values, categorical) for numeric, values in rows]
    )
    np.testing.assert_allclose(actual, expected, rtol=0.0, atol=PARITY_TOLERANCE)


def test_outlier_flag_matches_sklearn_predict(
    behavior_artifacts, feature_contract, behavior_dataset_path
):
    """``dec_score < 0`` must agree with ``IsolationForest.predict`` == -1.

    The agent derives ``is_outlier`` from the sign of the decision score rather
    than paying for a second forest traversal; confirm that shortcut holds.
    """
    import pandas as pd

    model, scaler, encoder, _ = behavior_artifacts
    numerical, categorical = feature_contract
    rows = _load_dataset_rows(behavior_dataset_path, numerical, categorical, limit=250)

    X_num = np.array([numeric for numeric, _ in rows], dtype=np.float64)
    frame = pd.DataFrame([dict(zip(categorical, values)) for _, values in rows])
    X_cat = encoder.transform(frame)
    if hasattr(X_cat, "toarray"):
        X_cat = X_cat.toarray()
    predictions = model.predict(scaler.transform(np.hstack([X_num, X_cat])))

    from app.agents.behavior.fast_inference import BehaviorInferenceEngine

    engine = BehaviorInferenceEngine(model, scaler, encoder, generation=0)
    for (numeric, values), prediction in zip(rows, predictions):
        score = engine.decision_score(numeric, values, categorical)
        assert int(score < 0.0) == int(prediction == -1)


def test_encoder_parity_column_by_column(behavior_artifacts, feature_contract):
    """The one-hot block must be positionally identical, not merely same-width."""
    import pandas as pd

    _, _, encoder, _ = behavior_artifacts
    _, categorical = feature_contract

    from app.agents.behavior.fast_inference import FastOneHotEncoder

    fast = FastOneHotEncoder(encoder)
    if not fast.supported:
        pytest.skip("Fast encoder opted out for this artifact.")

    # Every known category in every column, plus an unseen value per column.
    for column_index, categories in enumerate(encoder.categories_):
        for value in list(categories) + ["__NEVER_SEEN__"]:
            values = ["UNKNOWN"] * len(categorical)
            values[column_index] = str(value)
            frame = pd.DataFrame([dict(zip(categorical, values))])
            expected = encoder.transform(frame)
            if hasattr(expected, "toarray"):
                expected = expected.toarray()
            np.testing.assert_array_equal(fast.transform_row(values), expected[0])


def test_scaler_parity(behavior_artifacts):
    """Inline standardisation must equal ``StandardScaler.transform``."""
    _, scaler, _, _ = behavior_artifacts

    from app.agents.behavior.fast_inference import FastStandardScaler

    fast = FastStandardScaler(scaler)
    if not fast.supported:
        pytest.skip("Fast scaler opted out for this artifact.")

    rng = np.random.default_rng(20260825)
    for _ in range(50):
        row = rng.normal(scale=1000.0, size=scaler.n_features_in_)
        np.testing.assert_allclose(
            fast.transform_row(row),
            scaler.transform(row.reshape(1, -1))[0],
            rtol=1e-12,
            atol=1e-12,
        )


# ── Latency ───────────────────────────────────────────────────


def test_fast_path_meets_latency_budget(inference_engine, feature_contract, behavior_dataset_path):
    """Measure the improvement that justified writing the fast path at all.

    The middleware's overall budget is 10 ms average across four parallel
    agents, so the Behavior model alone is held to 2 ms. Printed numbers double
    as the report for the performance-validation section of the spec.
    """
    numerical, categorical = feature_contract
    rows = _load_dataset_rows(behavior_dataset_path, numerical, categorical, limit=200)

    # Warm up: first call touches the tables and the tree_ apply machinery.
    for numeric, values in rows[:5]:
        inference_engine.decision_score(numeric, values, categorical)
        inference_engine._sklearn_decision_score(numeric, values, categorical)

    fast_timings = []
    for numeric, values in rows:
        start = time.perf_counter()
        inference_engine.decision_score(numeric, values, categorical)
        fast_timings.append((time.perf_counter() - start) * 1000.0)

    reference_timings = []
    for numeric, values in rows[:25]:  # the slow path; a small sample is enough
        start = time.perf_counter()
        inference_engine._sklearn_decision_score(numeric, values, categorical)
        reference_timings.append((time.perf_counter() - start) * 1000.0)

    fast_timings.sort()
    fast_avg = statistics.mean(fast_timings)
    fast_p95 = fast_timings[int(len(fast_timings) * 0.95) - 1]
    reference_avg = statistics.mean(reference_timings)

    print(
        f"\n  Behavior inference — fast: avg {fast_avg:.3f} ms, p95 {fast_p95:.3f} ms, "
        f"min {fast_timings[0]:.3f} ms\n"
        f"  Behavior inference — sklearn reference: avg {reference_avg:.3f} ms\n"
        f"  speedup: {reference_avg / fast_avg:.1f}x"
    )

    assert fast_avg < 2.0, f"Average Behavior inference {fast_avg:.3f} ms exceeds the 2 ms budget"
    assert fast_p95 < 4.0, f"P95 Behavior inference {fast_p95:.3f} ms exceeds 4 ms"
    assert fast_avg < reference_avg, "The fast path is not faster than the reference path"
