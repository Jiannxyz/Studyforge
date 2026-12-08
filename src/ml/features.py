"""Training and inference use the same recent assessment-score features."""

from collections.abc import Sequence
from statistics import mean

from ml.contracts import LearningRisk

HISTORY_SIZE = 3
FEATURES = ("recent_mean_percent", "latest_percent", "latest_minus_earliest_percent")


def extract_features(scores: Sequence[float]) -> tuple[float, float, float] | None:
    """Use the three latest chronological observations, including legitimate zeroes."""
    window = scores[-HISTORY_SIZE:]
    if any(type(score) not in (int, float) or not 0 <= score <= 100 for score in window):
        raise ValueError("Assessment scores must be finite percentages from 0 to 100.")
    if len(window) < HISTORY_SIZE:
        return None
    return mean(window), window[-1], window[-1] - window[0]


def observed_category(score: float) -> LearningRisk:
    """Convert one future observed score into the versioned benchmark outcome."""
    if type(score) not in (int, float) or not 0 <= score <= 100:
        raise ValueError("The observed score must be a finite percentage from 0 to 100.")
    if score < 60:
        return LearningRisk.HIGH
    if score < 80:
        return LearningRisk.MODERATE
    return LearningRisk.ON_TRACK
