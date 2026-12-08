"""Exercise the risk estimator and the shared adaptive planning projection."""

from dataclasses import replace
from datetime import UTC, date, timedelta
from hashlib import sha256

import pytest

from ml import predictor
from ml.contracts import LearningRisk, RiskSource
from ml.features import extract_features, observed_category
from services.academic_contracts import AssessmentResultView, CourseView, TopicRecord
from services.planning_adapter import (
    AcademicSnapshot,
    preview_plan,
    rank_topics,
    with_risk_predictions,
)


def test_history_uses_three_latest_scores_and_counts_zero():
    assert extract_features((0, 80)) is None
    assert extract_features((100, 0, 60, 90)) == (50, 90, 90)
    with pytest.raises(ValueError, match="finite"):
        extract_features((0, 60, float("nan")))
    assert [observed_category(score) for score in (0, 60, 80)] == [
        LearningRisk.HIGH,
        LearningRisk.MODERATE,
        LearningRisk.ON_TRACK,
    ]


@pytest.mark.parametrize(
    ("score", "expected"),
    [(30, LearningRisk.HIGH), (72, LearningRisk.MODERATE), (98, LearningRisk.ON_TRACK)],
)
def test_bundled_model_predictions_are_repeatable(score, expected):
    first = predictor.estimate_risk((score,) * 3)
    assert first == predictor.estimate_risk((score,) * 3)
    assert first.source == RiskSource.MODEL
    assert first.category == expected and first.model_version == "1.0.0"
    assert sum(first.probabilities) == pytest.approx(1)
    assert first.evaluation.windows == 14449


def test_missing_model_and_invalid_artifact(tmp_path, monkeypatch):
    assert predictor.estimate_risk((0,)).source == RiskSource.INSUFFICIENT
    artifact = tmp_path / "broken.json"
    payload = b'{"schema": 99}'
    artifact.write_bytes(payload)
    with pytest.raises(ValueError, match="checksum"):
        predictor.load_model(artifact, "wrong")
    with pytest.raises(ValueError, match="version"):
        predictor.load_model(artifact, sha256(payload).hexdigest())
    monkeypatch.setattr(predictor, "bundled_model", lambda: None)
    assert predictor.estimate_risk((0, 0, 0)).source == RiskSource.FALLBACK


def test_planner_uses_model_and_ignores_future_history():
    now = date(2026, 12, 8)
    course = CourseView(course_id=1, code="DEMO", name="Fictional course")
    topic = TopicRecord(topic_id=1, course_id=1, title="Practice", difficulty=3)
    results = tuple(
        AssessmentResultView(
            result_id=index,
            topic_id=1,
            attempted_on=now - timedelta(days=4 - index),
            score_percent=score,
            assessment_name=f"Fictional assessment {index}",
        )
        for index, score in enumerate((40, 40, 40), 1)
    )
    future = replace(
        results[-1], result_id=4, attempted_on=now + timedelta(days=1), score_percent=100
    )
    snapshot = with_risk_predictions(
        AcademicSnapshot(now, UTC, (course,), (topic,), (*results, future), ()),
        predictor.estimate_risk,
    )
    ranking = rank_topics(snapshot)[0]
    assert ranking.risk_level == LearningRisk.HIGH and ranking.mastery_percent == 40
    assert ranking.prediction.source == RiskSource.MODEL
    assert "weighs 15%" in ranking.explanation
    plan = preview_plan(snapshot, now, 25, preview_ref="preview")
    assert plan.allocated_minutes == 25
    assert plan.allocations[0].priority_percent == ranking.priority_percent
