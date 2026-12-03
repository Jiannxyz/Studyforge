"""Topic operations consumed by the Topics ViewModel."""

from typing import Protocol

from services.academic_contracts import DeleteReceipt, Saved, TopicDraft, TopicView


class TopicService(Protocol):
    """Application interface for topic records and computed learning metrics."""

    def list_topics(self, course_id: int, search: str = "") -> list[TopicView]:
        """List the active topics matching the search in the selected course."""
        ...

    def get_topic(self, topic_id: int) -> TopicView:
        """Return topic detail, including its current derived mastery and risk."""
        ...

    def create_topic(self, course_id: int, draft: TopicDraft) -> Saved[TopicView]:
        """Create a topic and return it after persistence succeeds."""
        ...

    def update_topic(self, topic_id: int, draft: TopicDraft) -> Saved[TopicView]:
        """Update the editable topic fields and return the persisted result."""
        ...

    def delete_topic(self, topic_id: int) -> DeleteReceipt:
        """Remove a topic after dependency checks and return its persistent undo reference."""
        ...
