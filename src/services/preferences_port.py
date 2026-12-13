"""Preferences operations consumed by the Settings ViewModel."""

from typing import Protocol

from services.academic_contracts import PreferencesInput, PreferencesView, Theme


class PreferencesService(Protocol):
    """Application interface for the current account's study settings."""

    def get_preferences(self) -> PreferencesView:
        """Return saved preferences or defaults if the current account has no row."""
        ...

    def save_preferences(self, data: PreferencesInput) -> PreferencesView:
        """Persist the current account's preferences and return the confirmed values."""
        ...

    def save_theme(self, theme: Theme) -> PreferencesView:
        """Persist the current account's appearance and return the confirmed preferences."""
        ...
