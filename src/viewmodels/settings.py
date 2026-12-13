"""Flet-free state and commands for the Settings screen."""

from services.academic_contracts import PreferencesInput, PreferencesView, Theme
from services.application_errors import ApplicationError
from services.preferences_port import PreferencesService
from viewmodels.app_state import AcademicState


class SettingsViewModel:
    """Edit study settings while retaining the last preferences confirmed by the service."""

    def __init__(
        self, service: PreferencesService, *, academic_state: AcademicState | None = None
    ) -> None:
        self._service = service
        self._academic_state = academic_state
        cached = academic_state.preferences if academic_state is not None else None
        self.confirmed_preferences = cached if cached is not None else PreferencesView()
        self.daily_budget_minutes: int = self.confirmed_preferences.daily_budget_minutes
        self.theme: Theme = self.confirmed_preferences.theme
        self.last_saved: PreferencesView | None = None
        self.is_loading = False
        self.is_saving = False
        self.load_error: str | None = None
        self.save_error: str | None = None

    @property
    def has_unsaved_changes(self) -> bool:
        """Return whether the editable values differ from the confirmed settings."""
        return (
            type(self.daily_budget_minutes) is not int
            or self.daily_budget_minutes != self.confirmed_preferences.daily_budget_minutes
            or self.theme != self.confirmed_preferences.theme
        )

    def load_preferences(self) -> PreferencesView | None:
        """Load the settings or defaults for the current account through the service."""
        self.load_error = None
        self.is_loading = True
        try:
            preferences = self._service.get_preferences()
        except ApplicationError as error:
            self.load_error = str(error)
            return None
        finally:
            self.is_loading = False

        self._confirm(preferences)
        self.save_error = None
        return preferences

    def reset_to_defaults(self) -> None:
        """Put the defaults in the form for review before an explicit save."""
        defaults = PreferencesInput()
        self.daily_budget_minutes = defaults.daily_budget_minutes
        self.theme = defaults.theme
        self.save_error = None

    def save_preferences(self) -> PreferencesView | None:
        """Validate the form and apply only a settings response confirmed by the service."""
        self.save_error = None
        self.is_saving = True
        try:
            draft = PreferencesInput(
                daily_budget_minutes=self.daily_budget_minutes, theme=self.theme
            )
            saved = self._service.save_preferences(draft)
        except ApplicationError as error:
            self.save_error = str(error)
            return None
        finally:
            self.is_saving = False

        self.last_saved = saved
        self._confirm(saved)
        return saved

    def save_theme(self, theme: Theme) -> None:
        """Apply the confirmed appearance while keeping any in-progress budget edit."""
        saved = self._service.save_theme(theme)
        self.last_saved = saved
        self._confirm(saved, keep_budget_draft=True)

    def _confirm(self, preferences: PreferencesView, *, keep_budget_draft: bool = False) -> None:
        if not keep_budget_draft or (
            type(self.daily_budget_minutes) is int
            and self.daily_budget_minutes == self.confirmed_preferences.daily_budget_minutes
        ):
            self.daily_budget_minutes = preferences.daily_budget_minutes
        self.confirmed_preferences = preferences
        self.theme = preferences.theme
        if self._academic_state is not None:
            self._academic_state.update_preferences(preferences)
