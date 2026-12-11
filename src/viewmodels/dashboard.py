"""Flet-free state for the academic overview and ranked study recommendations."""

from dataclasses import dataclass
from threading import Lock

from services.academic_contracts import (
    DashboardSummary,
    DashboardView,
    PreferencesView,
    RankedTopic,
)
from services.application_errors import ApplicationError
from services.dashboard_port import DashboardService
from viewmodels.app_state import AcademicChange, AcademicState


@dataclass(frozen=True)
class DashboardRiskRow:
    """One risk category with its count and percentage of active topics."""

    label: str
    count: int
    share_percent: float | None


class DashboardViewModel:
    """Read one dashboard at a time and refresh after confirmed shared-state changes."""

    def __init__(
        self, service: DashboardService, *, academic_state: AcademicState | None = None
    ) -> None:
        self._service = service
        self._lock = Lock()
        self._closed = False
        self._started = False
        self._revision = 0
        preferences = academic_state.preferences if academic_state is not None else None
        self._observed_budget = (preferences or PreferencesView()).daily_budget_minutes
        self.dashboard: DashboardView | None = None
        self.is_loading = False
        self.error: str | None = None
        self._subscriptions = (
            (
                academic_state.subscribe(self._on_academic_change),
                academic_state.subscribe_preferences(self._on_preferences_change),
            )
            if academic_state is not None
            else ()
        )

    @property
    def summary(self) -> DashboardSummary | None:
        """Return the last confirmed summary, if loaded."""
        dashboard = self.dashboard
        return dashboard.summary if dashboard is not None else None

    @property
    def risk_summary(self) -> tuple[DashboardRiskRow, ...]:
        """Partition active topics by recorded risk, with unassessed topics shown separately."""
        summary = self.summary
        if summary is None:
            return ()
        counts = (
            ("On Track", summary.on_track_topic_count),
            ("Moderate Risk", summary.moderate_risk_topic_count),
            ("High Risk", summary.high_risk_topic_count),
            ("Unassessed", summary.unassessed_topic_count),
        )
        total = summary.topic_count
        return tuple(
            DashboardRiskRow(label, count, 100 * count / total if total else None)
            for label, count in counts
        )

    @property
    def ranked_topics(self) -> tuple[RankedTopic, ...]:
        """Return the engine's recommendation order and explanations."""
        dashboard = self.dashboard
        return dashboard.ranked_topics if dashboard is not None else ()

    @property
    def upcoming_assessments(self) -> tuple[RankedTopic, ...]:
        """Return dated topics due today or later, earliest first with engine-ranked ties."""
        upcoming = [
            topic
            for topic in self.ranked_topics
            if topic.days_until_assessment is not None and topic.days_until_assessment >= 0
        ]
        return tuple(sorted(upcoming, key=lambda topic: topic.days_until_assessment or 0))

    @property
    def is_empty(self) -> bool:
        """Indicate that a confirmed dashboard contains no active courses."""
        summary = self.summary
        return summary is not None and summary.course_count == 0

    def refresh(self) -> bool:
        """Load or refresh the dashboard, leaving any current refresh to finish."""
        with self._lock:
            if self._closed or self.is_loading:
                return False
            self._started = True
            self.is_loading = True
            self.error = None
        return self._read_dashboard()

    def close(self) -> None:
        """Release subscriptions and discard displayed and in-flight data on disposal."""
        with self._lock:
            self._closed = True
            self.dashboard = None
            self.error = None
            self.is_loading = False
        for unsubscribe in self._subscriptions:
            unsubscribe()

    def _on_academic_change(self, _change: AcademicChange) -> None:
        self._refresh_after_change()

    def _on_preferences_change(self, preferences: PreferencesView) -> None:
        self._refresh_after_change(budget=preferences.daily_budget_minutes)

    def _refresh_after_change(self, *, budget: int | None = None) -> None:
        with self._lock:
            if self._closed:
                return
            if budget is not None:
                if budget == self._observed_budget:
                    return
                self._observed_budget = budget
            if not self._started:
                return
            self._revision += 1
            if self.is_loading:
                return
            self.is_loading = True
            self.error = None
        self._read_dashboard()

    def _read_dashboard(self) -> bool:
        while True:
            with self._lock:
                if self._closed:
                    return False
                revision = self._revision
            try:
                dashboard = self._service.get_dashboard()
                error = None
            except ApplicationError as exc:
                dashboard = None
                error = str(exc)
            except BaseException:
                with self._lock:
                    self.is_loading = False
                raise

            with self._lock:
                if self._closed:
                    return False
                if revision != self._revision:
                    continue
                if dashboard is not None:
                    self.dashboard = dashboard
                    self._observed_budget = dashboard.daily_budget_minutes
                self.error = error
                self.is_loading = False
                return dashboard is not None
