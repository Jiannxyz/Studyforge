"""Ordinary errors shared by academic services and ViewModels."""


class ApplicationError(Exception):
    """A business operation failed with a message suitable for the user."""


class ValidationError(ApplicationError, ValueError):
    """A field or action input violates an ordinary business rule."""


class InvalidTransitionError(ValidationError):
    """The current study-session state or date does not allow the action."""


class NotFoundError(ApplicationError):
    """The requested record is unavailable."""


class ConflictError(ApplicationError):
    """The requested change conflicts with current application data."""


class StalePlanError(ConflictError):
    """Current planning data requires a fresh study-plan preview."""


class PersistenceError(ApplicationError):
    """The application could not complete a read or save."""
