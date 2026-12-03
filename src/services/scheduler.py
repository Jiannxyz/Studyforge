"""Allocate a single available study window using the largest-remainder method."""

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from services.learning_engine import TopicInput, TopicRecommendation, rank_topics


@dataclass(frozen=True)
class StudyAllocation:
    """One ranked recommendation and its whole-minute share of the study window."""

    recommendation: TopicRecommendation
    minutes: int


def plan_study(topics: Iterable[TopicInput], available_minutes: int) -> list[StudyAllocation]:
    """Allocate the full budget across nonempty topics in recommendation order.

    Equal weights apply when every priority is zero. Tied fractional remainders
    favor the earlier recommendation. A short window can give some topics zero
    minutes. Shares express relative priority, not time required for mastery.
    """
    if type(available_minutes) is not int or available_minutes < 0:
        raise ValueError("available_minutes must be a nonnegative whole number")
    ranked = rank_topics(topics)
    if not ranked:
        return []

    # Exact arithmetic on the published priorities keeps rounding within the budget.
    weights = [Fraction(str(item.priority)) for item in ranked]
    total = sum(weights)
    if not total:
        weights = [Fraction(1)] * len(ranked)
        total = len(ranked)
    shares = [available_minutes * weight / total for weight in weights]
    minutes = [int(share) for share in shares]
    by_remainder = sorted(range(len(ranked)), key=lambda i: shares[i] - minutes[i], reverse=True)
    for index in by_remainder[: available_minutes - sum(minutes)]:
        minutes[index] += 1
    return [StudyAllocation(item, count) for item, count in zip(ranked, minutes, strict=True)]
