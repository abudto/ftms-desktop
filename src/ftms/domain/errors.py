"""Errors raised when a flight test rule is broken. The UI shows their message to the user."""


class FtmsError(Exception):
    """Base class for all expected FTMS errors."""


class InvalidTransitionError(FtmsError):
    """A record was asked to move to a status its workflow does not allow."""

    def __init__(self, current: str, new: str) -> None:
        super().__init__(f"Cannot change status from {current} to {new}.")
        self.current = current
        self.new = new
