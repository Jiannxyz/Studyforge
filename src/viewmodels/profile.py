"""Confirmed profile picture state for one signed-in workspace."""

from services.account_port import DesktopAccounts
from services.application_errors import ApplicationError


class ProfileViewModel:
    """Keep the displayed picture aligned with the account service."""

    def __init__(self, accounts: DesktopAccounts) -> None:
        self._accounts = accounts
        self.picture: bytes | None = None
        self.load_error: str | None = None

    def load_picture(self) -> None:
        """Read the current account's picture and retain any safe error message."""
        self.load_error = None
        try:
            self.picture = self._accounts.profile_picture()
        except ApplicationError as error:
            self.load_error = str(error)

    def set_picture(self, picture: bytes) -> None:
        """Display the selected picture after the service confirms the save."""
        self._accounts.set_profile_picture(picture)
        self.picture = picture
        self.load_error = None

    def remove_picture(self) -> None:
        """Return to initials after the service confirms removal."""
        self._accounts.remove_profile_picture()
        self.picture = None
        self.load_error = None
