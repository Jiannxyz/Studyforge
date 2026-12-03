"""Tests for mastery, risk boundaries, priority weights and explanations."""

from dataclasses import replace

import pytest

from services.learning_engine import LearningRisk, TopicInput, rank_topics

BASE = TopicInput("algebra", 1, (100,), 14, 0)


@pytest.mark.parametrize(
    ("scores", "mastery", "risk"),
    [
        ((40, 70), 55, LearningRisk.HIGH),
        ((0,), 0, LearningRisk.HIGH),
        ((59.99,), 59.99, LearningRisk.HIGH),
        ((60,), 60, LearningRisk.MODERATE),
        ((79.99,), 79.99, LearningRisk.MODERATE),
        ((70, 90), 80, LearningRisk.ON_TRACK),
        ((100,), 100, LearningRisk.ON_TRACK),
        ((), None, LearningRisk.MODERATE),
    ],
)
def test_mastery_and_provisional_risk(scores, mastery, risk):
    (result,) = rank_topics([replace(BASE, scores=scores)])
    assert result.mastery_percent == mastery
    assert result.risk == risk
    if mastery is None:
        assert result.priority == 0.2
        assert "Not yet assessed" in result.explanation
        assert "provisional" in result.explanation
    else:
        assert result.priority == pytest.approx(0.4 * (1 - mastery / 100))


@pytest.mark.parametrize(("days", "priority"), [(-3, 0.3), (0, 0.3), (7, 0.15), (14, 0), (18, 0)])
def test_deadline_horizon(days, priority):
    (result,) = rank_topics([replace(BASE, days_remaining=days)])
    assert result.priority == priority
    assert f"Days to assessment: {days}" in result.explanation


def test_priority_extremes_and_top_reason():
    maximum = replace(
        BASE, topic_id="high", scores=(0,), days_remaining=0, difficulty=5, review_urgency=1
    )
    high, low = rank_topics([BASE, maximum])
    assert (high.priority, low.priority) == (1, 0)
    assert "Largest contribution: knowledge gap" in high.explanation
    assert "All four priority factors are zero" in low.explanation


@pytest.mark.parametrize(("urgency", "expected"), [(0, 0.0375), (0.9, 0.15), (1, 0.15)])
def test_missed_session_adjustment(urgency, expected):
    (result,) = rank_topics([replace(BASE, review_urgency=urgency, last_session_missed=True)])
    assert result.priority == expected
    assert "missed session" in result.explanation


def test_equal_priorities_and_updated_scores():
    other = replace(BASE, topic_id="biology")
    ranked = rank_topics([other, BASE])
    assert [r.topic_id for r in ranked] == ["algebra", "biology"]
    assert ranked == rank_topics([BASE, other])
    changed, original = rank_topics([BASE, replace(other, scores=(50,))])
    assert changed.topic_id == "biology"
    assert original == ranked[0]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("topic_id", " "),
        ("topic_id", 1),
        ("difficulty", 0),
        ("difficulty", 6),
        ("difficulty", True),
        ("days_remaining", 1.5),
        ("scores", [5]),
        ("scores", (-1,)),
        ("scores", (101,)),
        ("scores", (float("nan"),)),
        ("scores", (float("inf"),)),
        ("scores", (True,)),
        ("review_urgency", -0.1),
        ("review_urgency", 1.1),
        ("review_urgency", float("-inf")),
        ("review_urgency", "1"),
        ("last_session_missed", 1),
    ],
)
def test_invalid_topic_fields(field, value):
    with pytest.raises(ValueError, match=field):
        replace(BASE, **{field: value})


@pytest.mark.parametrize("topics", [[BASE, BASE], ["algebra"], None, ""])
def test_invalid_topic_collection(topics):
    with pytest.raises(ValueError):
        rank_topics(topics)
