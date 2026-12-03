"""Tests for deterministic whole-minute allocations within the available budget."""

from dataclasses import replace

import pytest

from services.learning_engine import TopicInput
from services.scheduler import plan_study

A = TopicInput("A", 1, (0,), 14, 0)
B = replace(A, topic_id="B", scores=(50,))


def test_proportional_minutes_and_changed_inputs():
    plan = plan_study([A, B], 5)
    assert [row.minutes for row in plan] == [3, 2]
    assert plan == plan_study([B, A], 5)
    assert [row.minutes for row in plan_study([A, B], 6)] == [4, 2]
    changed = plan_study([replace(A, scores=(100,)), B], 5)
    assert [(row.recommendation.topic_id, row.minutes) for row in changed] == [("B", 5), ("A", 0)]


@pytest.mark.parametrize("score", [0, 100])
def test_tied_remainders_use_rank_order_even_when_all_priorities_zero(score):
    equal = [replace(A, topic_id=name, scores=(score,)) for name in ("C", "B", "A")]
    plan = plan_study(equal, 2)
    assert [(row.recommendation.topic_id, row.minutes) for row in plan] == [
        ("A", 1),
        ("B", 1),
        ("C", 0),
    ]


@pytest.mark.parametrize("budget", [0, 1, 7, 60, 101, 10**18 + 1])
def test_exact_budget_and_nonnegative_whole_minutes(budget):
    plan = plan_study([A, B, replace(B, topic_id="C", scores=())], budget)
    assert len(plan) == 3
    assert all(type(row.minutes) is int and row.minutes >= 0 for row in plan)
    assert sum(row.minutes for row in plan) == budget


def test_empty_and_single_topic_windows():
    assert plan_study([], 60) == []
    (only,) = plan_study([A], 17)
    assert only.minutes == 17


@pytest.mark.parametrize("budget", [-1, 2.5, True, "30", None])
def test_invalid_budget_even_with_empty_topic_list(budget):
    with pytest.raises(ValueError, match="available_minutes"):
        plan_study([], budget)
