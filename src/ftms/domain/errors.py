"""Errors raised when a flight test rule is broken. The UI shows their message to the user."""


class FtmsError(Exception):
    """Base class for all expected FTMS errors."""


class InvalidTransitionError(FtmsError):
    """A record was asked to move to a status its workflow does not allow."""

    def __init__(self, current: str, new: str) -> None:
        super().__init__(f"Cannot change status from {current} to {new}.")
        self.current = current
        self.new = new


class ValidationError(FtmsError):
    """Input that is missing or not allowed. Holds one message per problem."""

    def __init__(self, *problems: str) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


class ArchivedProgramError(FtmsError):
    """Someone tried to change an archived program (SRS-PRG-004)."""

    def __init__(self, name: str) -> None:
        super().__init__(f"{name} is archived, so it can only be read.")


class NotFoundError(FtmsError):
    """A record that was asked for does not exist."""


class SafetyGateError(FtmsError):
    """A test point has no approved hazard analysis, so it must not be flown (SRS-SEQ-003)."""
