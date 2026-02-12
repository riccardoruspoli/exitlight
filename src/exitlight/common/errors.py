class ExitLightError(Exception):
    """Base exception for known, user-facing errors."""

    exit_code = 1

    def __init__(self, message: str, *, exit_code: int | None = None) -> None:
        super().__init__(message)
        if exit_code is not None:
            self.exit_code = exit_code


class UsageError(ExitLightError):
    """Raised for invalid CLI usage and invalid user input."""

    exit_code = 2


class OutputError(ExitLightError):
    """Raised when generating or writing output fails."""

    exit_code = 1


class DependencyError(ExitLightError):
    """Raised when a required dependency is missing or misconfigured."""

    exit_code = 1
