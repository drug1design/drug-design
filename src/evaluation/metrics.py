"""Metrics for continuous DTI affinity predictions."""

from __future__ import annotations

import numpy as np
from scipy.stats import rankdata


def mse(y_true, y_pred) -> float:
    actual = np.asarray(y_true, dtype=float).reshape(-1)
    predicted = np.asarray(y_pred, dtype=float).reshape(-1)
    _check_lengths(actual, predicted)
    return float(np.mean(np.square(actual - predicted)))


def rmse(y_true, y_pred) -> float:
    return float(np.sqrt(mse(y_true, y_pred)))


def pearson(y_true, y_pred) -> float:
    actual = np.asarray(y_true, dtype=float).reshape(-1)
    predicted = np.asarray(y_pred, dtype=float).reshape(-1)
    _check_lengths(actual, predicted)
    if actual.size < 2 or np.ptp(actual) == 0 or np.ptp(predicted) == 0:
        return float("nan")
    return float(np.corrcoef(actual, predicted)[0, 1])


def spearman(y_true, y_pred) -> float:
    actual = np.asarray(y_true, dtype=float).reshape(-1)
    predicted = np.asarray(y_pred, dtype=float).reshape(-1)
    _check_lengths(actual, predicted)
    return pearson(rankdata(actual), rankdata(predicted))


def concordance_index(y_true, y_pred) -> float:
    """Fraction of comparable pairs ordered correctly; prediction ties count half."""
    actual = np.asarray(y_true, dtype=float).reshape(-1)
    predicted = np.asarray(y_pred, dtype=float).reshape(-1)
    _check_lengths(actual, predicted)

    concordant = 0.0
    comparable = 0
    left, right = np.triu_indices(actual.size, k=1)
    truth_delta = actual[left] - actual[right]
    valid = truth_delta != 0
    if np.any(valid):
        pred_delta = predicted[left[valid]] - predicted[right[valid]]
        truth_delta = truth_delta[valid]
        concordant += float(np.count_nonzero(truth_delta * pred_delta > 0))
        concordant += 0.5 * float(np.count_nonzero(pred_delta == 0))
        comparable = int(valid.sum())
    return float(concordant / comparable) if comparable else float("nan")


def _check_lengths(actual: np.ndarray, predicted: np.ndarray) -> None:
    if actual.size != predicted.size:
        raise ValueError(f"y_true and y_pred lengths differ: {actual.size} != {predicted.size}")
    if actual.size == 0:
        raise ValueError("metrics require at least one observation")


def regression_metrics(y_true, y_pred) -> dict[str, float]:
    """Return the requested five metrics in a stable key order."""
    return {
        "mse": mse(y_true, y_pred),
        "rmse": rmse(y_true, y_pred),
        "pearson": pearson(y_true, y_pred),
        "spearman": spearman(y_true, y_pred),
        "concordance_index": concordance_index(y_true, y_pred),
    }


# Convenient explicit alias for callers expecting a generic metrics function.
all_metrics = regression_metrics
