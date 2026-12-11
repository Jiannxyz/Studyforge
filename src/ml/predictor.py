"""Validate and execute a portable estimator exported from scikit-learn."""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache
from hashlib import sha256
from math import exp, isfinite
from pathlib import Path
from struct import pack, unpack

from ml.contracts import LearningRisk, ModelEvaluation, RiskPrediction, RiskSource
from ml.features import FEATURES, HISTORY_SIZE, extract_features

type Vector = tuple[float, float, float]
type Estimate = Callable[[Vector], Vector]

_ARTIFACT = Path(__file__).resolve().parents[1] / "assets" / "models" / "learning-risk-v1.json"
# Updated with the fitted artifact. Source and frozen builds resolve the same bundled file.
_ARTIFACT_SHA256 = "c81e2a7a0c735e983c1a2e94c96ca9a97c46752f848d7f7572296e210c4b5dc7"


@dataclass(frozen=True)
class RiskModel:
    """A versioned read-only estimator with fixed input and output ordering."""

    version: str
    algorithm: str
    probabilities: Estimate
    evaluation: ModelEvaluation


def _number(raw: object) -> float:
    if type(raw) not in (float, int) or not isfinite(raw):
        raise ValueError("Expected a finite model parameter.")
    return float(raw)


def _vector(raw: object) -> Vector:
    if not isinstance(raw, list) or len(raw) != 3:
        raise ValueError("Expected three model parameters.")
    return _number(raw[0]), _number(raw[1]), _number(raw[2])


def _logistic(payload: dict) -> Estimate:
    scale = _vector(payload["scale"])
    mean = _vector(payload["mean"])
    bias = _vector(payload["bias"])
    weights = tuple(_vector(row) for row in payload["weights"])
    if len(weights) != 3 or min(scale) <= 0:
        raise ValueError("Invalid logistic model dimensions.")

    def predict(values: Vector) -> Vector:
        normalized = [(x - mu) / step for x, mu, step in zip(values, mean, scale, strict=True)]
        logits = [
            offset + sum(w * x for w, x in zip(row, normalized, strict=True))
            for row, offset in zip(weights, bias, strict=True)
        ]
        peak = max(logits)
        first, second, third = (exp(logit - peak) for logit in logits)
        total = first + second + third
        return first / total, second / total, third / total

    return predict


def _tree(raw: list, depth: int = 0) -> Estimate:
    if depth > 12 or not isinstance(raw, list):
        raise ValueError("Invalid tree depth or node.")
    if len(raw) == 3:
        probabilities = _vector(raw)
        if min(probabilities) < 0 or abs(sum(probabilities) - 1) > 1e-7:
            raise ValueError("Invalid leaf probabilities.")
        return lambda _: probabilities
    if len(raw) != 4 or type(raw[0]) is not int or raw[0] not in range(3):
        raise ValueError("Invalid tree split.")
    feature, threshold = raw[0], _number(raw[1])
    left, right = _tree(raw[2], depth + 1), _tree(raw[3], depth + 1)
    return lambda values: (left if values[feature] <= threshold else right)(values)


def _forest(payload: dict) -> Estimate:
    raw = payload["trees"]
    if not isinstance(raw, list) or not 1 <= len(raw) <= 96:
        raise ValueError("Invalid number of trees.")
    trees = tuple(_tree(node) for node in raw)

    def predict(values: Vector) -> Vector:
        # scikit-learn's tree predictors compare float32 input against fitted thresholds.
        first, second, third = (unpack("<f", pack("<f", item))[0] for item in values)
        votes = [tree((first, second, third)) for tree in trees]
        return tuple(sum(column) / len(trees) for column in zip(*votes, strict=True))

    return predict


def load_model(path: Path, expected_sha256: str) -> RiskModel:
    """Validate a fixed JSON model checksum, schema, class ordering and parameters."""
    if path.stat().st_size > 1_000_000:
        raise ValueError("The model artifact exceeds the bundled size limit.")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("The risk model checksum does not match.")
    try:
        payload = json.loads(raw)
        if payload["schema"] != 1 or payload["version"] != "1.0.0":
            raise ValueError("Unsupported risk model version.")
        if tuple(payload["features"]) != FEATURES or payload["classes"] != list(LearningRisk):
            raise ValueError("The risk model feature or class ordering is incompatible.")
        algorithm = payload["algorithm"]
        if algorithm not in {"logistic_regression", "decision_tree", "random_forest"}:
            raise ValueError("Unsupported risk estimator.")
        predict = _logistic(payload) if algorithm == "logistic_regression" else _forest(payload)
        metrics = payload["evaluation"]
        size = metrics["windows"]
        accuracy, macro_f1 = _number(metrics["accuracy"]), _number(metrics["macro_f1"])
        if type(size) is not int or size < 1 or not 0 <= min(accuracy, macro_f1):
            raise ValueError("Invalid benchmark metadata.")
        if max(accuracy, macro_f1) > 1:
            raise ValueError("Invalid benchmark scores.")
        return RiskModel(
            payload["version"], algorithm, predict, ModelEvaluation(size, accuracy, macro_f1)
        )
    except (OverflowError, RecursionError, KeyError, TypeError) as error:
        raise ValueError("Invalid risk model format.") from error


@cache
def bundled_model() -> RiskModel | None:
    """Load only the checked-in model, with a deterministic fallback if unavailable."""
    try:
        return load_model(_ARTIFACT, _ARTIFACT_SHA256)
    except (OSError, ValueError):
        return None


def estimate_risk(scores: Sequence[float]) -> RiskPrediction:
    """Estimate risk from recorded scores, keeping sparse histories explicit."""
    features = extract_features(scores)
    observations = min(len(scores), HISTORY_SIZE)
    if features is None:
        return RiskPrediction(RiskSource.INSUFFICIENT, observations)
    model = bundled_model()
    if model is None:
        return RiskPrediction(RiskSource.FALLBACK, observations)
    return RiskPrediction(
        RiskSource.MODEL,
        observations,
        model.version,
        model.probabilities(features),
        model.evaluation,
    )
