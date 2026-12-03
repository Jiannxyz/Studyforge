"""Application-facing read interface for the academic dashboard."""

from typing import Protocol

from services.academic_contracts import DashboardSummary, DashboardView


class DashboardService(Protocol):
    """Read dashboard data from the active records available to the current account."""

    def get_dashboard(self) -> DashboardView:
        """Return summary, recommendations, and study capacity for one local date.

        The concrete service supplies the approved active records and confirmed
        preferences together to the planning adapter.
        """
        ...

    def advising_summary(self, learner_id: int) -> DashboardSummary:
        """Return academic progress within an explicit adviser assignment."""
        ...
