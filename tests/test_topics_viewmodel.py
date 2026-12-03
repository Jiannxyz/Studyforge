"""Headless Topic Management tests with service doubles."""

from dataclasses import replace
from datetime import date
from unittest.mock import Mock

import pytest

from services.academic_contracts import PlanAllocation, PlanPreview, Saved, TopicDraft, TopicView
from services.application_errors import ConflictError, NotFoundError, PersistenceError
from services.learning_engine import LearningRisk
from services.planner_port import PlannerService
from services.topic_port import TopicService
from viewmodels.app_state import AcademicChange, AcademicState
from viewmodels.planner import PlannerViewModel
from viewmodels.topics import TopicsViewModel

TOPIC = TopicView(
    course_id=3,
    topic_id=5,
    title="Retrieval Practice",
    mastery_percent=None,
    risk_level=LearningRisk.MODERATE,
)
DAY = date(2026, 12, 4)


@pytest.fixture
def service() -> Mock:
    return Mock(spec=TopicService)


def test_load_topics_keeps_last_confirmed_course_and_search(service):
    viewmodel = TopicsViewModel(service)
    service.list_topics.side_effect = ([TOPIC], NotFoundError("Course unavailable."), [])
    assert not viewmodel.is_empty
    assert viewmodel.load_topics(3, "practice")
    assert not viewmodel.load_topics(4)
    assert (viewmodel.course_id, viewmodel.search, viewmodel.topics) == (3, "practice", (TOPIC,))
    assert viewmodel.list_error == "Course unavailable."
    assert not viewmodel.is_loading
    assert viewmodel.load_topics(3, "no match")
    assert viewmodel.is_empty and viewmodel.list_error is None
    service.list_topics.assert_called_with(3, "no match")


def test_selected_topic_handles_errors_and_course_changes(service):
    viewmodel = TopicsViewModel(service)
    service.get_topic.side_effect = (TOPIC, NotFoundError("Topic unavailable."))
    assert viewmodel.load_topic(5) is TOPIC
    assert viewmodel.load_topic(6) is None
    assert viewmodel.selected_topic is TOPIC
    assert viewmodel.detail_error == "Topic unavailable."
    assert not viewmodel.is_loading_detail
    service.list_topics.return_value = []
    assert viewmodel.load_topics(4)
    assert viewmodel.selected_topic is None and viewmodel.detail_error is None


def test_create_uses_validated_input_and_notifies_other_views(service):
    state = AcademicState()
    events = []
    state.subscribe(events.append)
    planner_service = Mock(spec=PlannerService)
    planner_service.preview_plan.return_value = PlanPreview(
        "fixture",
        DAY,
        DAY,
        20,
        0,
        20,
        20,
        0,
        (PlanAllocation(5, "Retrieval Practice", 20, 30, "Review"),),
    )
    planner = PlannerViewModel(planner_service, academic_state=state)
    assert planner.preview_plan(DAY) is not None

    viewmodel = TopicsViewModel(service, academic_state=state)
    receipt = Saved(record=TOPIC)
    service.create_topic.return_value = receipt
    service.list_topics.return_value = [TOPIC]
    assert viewmodel.create_topic(3, " Retrieval Practice ") is receipt
    service.create_topic.assert_called_once_with(3, TopicDraft(title="Retrieval Practice"))
    service.list_topics.assert_called_once_with(3, "")
    assert viewmodel.topics == (TOPIC,)
    assert not viewmodel.is_saving
    assert events == [AcademicChange.TOPICS_CHANGED]
    assert planner.preview is None
    planner.close()


def test_update_returns_receipt_even_when_list_refresh_fails(service):
    state = AcademicState()
    events = []
    state.subscribe(events.append)
    viewmodel = TopicsViewModel(service, academic_state=state)
    edited = replace(TOPIC, title="Spaced Review", difficulty=5, next_assessment_on=DAY)
    receipt = Saved(record=edited)
    service.list_topics.side_effect = ([TOPIC], PersistenceError("Could not refresh."))
    service.get_topic.return_value = TOPIC
    service.update_topic.return_value = receipt
    assert viewmodel.load_topics(3, "practice")
    assert viewmodel.load_topic(5) is TOPIC

    assert viewmodel.update_topic(5, "Spaced Review", 5, DAY) is receipt
    service.update_topic.assert_called_once_with(
        5, TopicDraft(title="Spaced Review", difficulty=5, next_assessment_on=DAY)
    )
    service.list_topics.assert_called_with(3, "practice")
    assert viewmodel.selected_topic is edited
    assert viewmodel.topics == (TOPIC,)
    assert viewmodel.list_error == "Could not refresh." and viewmodel.save_error is None
    assert events == [AcademicChange.TOPICS_CHANGED]


def test_invalid_and_rejected_saves_do_not_publish(service):
    state = AcademicState()
    events = []
    state.subscribe(events.append)
    viewmodel = TopicsViewModel(service, academic_state=state)
    assert viewmodel.create_topic(3, " ", 3) is None
    assert "topic title" in viewmodel.save_error
    service.create_topic.assert_not_called()
    service.update_topic.side_effect = ConflictError("Duplicate title.")
    assert viewmodel.update_topic(5, "Duplicate", 3, None) is None
    assert viewmodel.save_error == "Duplicate title."
    service.list_topics.assert_not_called()
    assert events == []
