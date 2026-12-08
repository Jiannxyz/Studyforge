"""Compose academic ViewModels using services supplied by the account boundary."""

from services.account_port import WorkspaceServices
from viewmodels.app_state import AcademicState
from viewmodels.assessments import AssessmentsViewModel
from viewmodels.courses import CoursesViewModel
from viewmodels.dashboard import DashboardViewModel
from viewmodels.planner import PlannerViewModel
from viewmodels.settings import SettingsViewModel
from viewmodels.topics import TopicsViewModel
from viewmodels.undo import UndoViewModel


class AcademicWorkspace:
    """Own one group of ViewModels and their shared state for a desktop workspace."""

    def __init__(self, services: WorkspaceServices) -> None:
        self.services = services
        self.state = AcademicState()
        self.courses = CoursesViewModel(services.courses, academic_state=self.state)
        self.topics = TopicsViewModel(services.topics, academic_state=self.state)
        self.assessments = AssessmentsViewModel(services.assessments, academic_state=self.state)
        self.planner = PlannerViewModel(services.planner, academic_state=self.state)
        self.settings = SettingsViewModel(services.preferences, academic_state=self.state)
        self.undo = UndoViewModel(services.undo, academic_state=self.state)
        self.dashboard = DashboardViewModel(services.dashboard, academic_state=self.state)

    def close(self) -> None:
        """Dispose subscriptions before the UI removes this workspace."""
        self.dashboard.close()
        self.undo.close()
        self.planner.close()
        self.assessments.close()
        self.topics.close()
        self.courses.close()
