"""Values shared by training, offline inference and study planning."""

from dataclasses import dataclass
from enum import StrEnum


class LearningRisk(StrEnum):
    """Categories for the next observed assessment score."""

    ON_TRACK = "On Track"
    MODERATE = "Moderate Risk"
    HIGH = "High Risk"


class RiskSource(StrEnum):
    """Provenance of the estimate presented to a learner."""

    MODEL = "Trained model"
    INSUFFICIENT = "Rule-based · insufficient assessment history"
    FALLBACK = "Rule-based · model unavailable"


@dataclass(frozen=True)
class ModelEvaluation:
    """Published held-out source-dataset metrics for the bundled estimator."""

    windows: int
    accuracy: float
    macro_f1: float


@dataclass(frozen=True)
class RiskPrediction:
    """A training-backed estimate or the reason the rules remain in use."""

    source: RiskSource
    observations: int
    model_version: str | None = None
    probabilities: tuple[float, float, float] | None = None
    evaluation: ModelEvaluation | None = None

    @property
    def category(self) -> LearningRisk | None:
        """Return the highest-probability class, preferring higher risk in a tie."""
        if self.probabilities is None:
            return None
        index = max(range(3), key=lambda index: (self.probabilities[index], index))
        return tuple(LearningRisk)[index]

    @property
    def expected_risk(self) -> float:
        """Return the model's weighted risk on the 0–1 planning scale."""
        if self.probabilities is None:
            return 0.0
        return 0.5 * self.probabilities[1] + self.probabilities[2]
