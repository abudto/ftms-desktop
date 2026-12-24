"""Status flows for requirements, test points and hazard analyses.

Each flow is a table that lists, for every status, the statuses that may follow it.
What triggers a change (for example, an FTHA approval) belongs in the service layer.
"""

from collections.abc import Iterable, Mapping
from enum import StrEnum

from ftms.domain.errors import InvalidTransitionError


class RequirementStatus(StrEnum):
    SUBMITTED = "Submitted"
    UNDER_REVIEW = "Under review"
    ACCEPTED = "Accepted"
    RETURNED = "Returned"
    PLANNED = "Planned"
    SATISFIED = "Satisfied"


class TestPointStatus(StrEnum):
    __test__ = False  # tells pytest that this is not a test class

    PLANNED = "Planned"
    READY = "Ready"
    SCHEDULED = "Scheduled"
    FLOWN = "Flown"
    CLEARED = "Cleared"


class FthaStatus(StrEnum):
    DRAFT = "Draft"
    SUBMITTED = "Submitted"
    APPROVED = "Approved"
    REJECTED = "Rejected"


class FlightStatus(StrEnum):
    PLANNED = "Planned"
    CLOSED = "Closed"


class PointResult(StrEnum):
    """How a test point went on a flight (SRS-LOG-002)."""

    GOOD = "Good"
    REPEAT = "Repeat"
    ABORT = "Abort"
    NO_TEST = "No-test"


# SRS-FTR-003
REQUIREMENT_FLOW: Mapping[RequirementStatus, frozenset[RequirementStatus]] = {
    RequirementStatus.SUBMITTED: frozenset({RequirementStatus.UNDER_REVIEW}),
    RequirementStatus.UNDER_REVIEW: frozenset(
        {RequirementStatus.ACCEPTED, RequirementStatus.RETURNED}
    ),
    RequirementStatus.RETURNED: frozenset({RequirementStatus.SUBMITTED}),
    RequirementStatus.ACCEPTED: frozenset({RequirementStatus.PLANNED}),
    RequirementStatus.PLANNED: frozenset({RequirementStatus.SATISFIED}),
    RequirementStatus.SATISFIED: frozenset(),
}

# From what needs attention first to what is finished (SRS-FTR-013)
_REQUIREMENT_ORDER = (
    RequirementStatus.RETURNED,
    RequirementStatus.SUBMITTED,
    RequirementStatus.UNDER_REVIEW,
    RequirementStatus.ACCEPTED,
    RequirementStatus.PLANNED,
    RequirementStatus.SATISFIED,
)


def combined_status(statuses: Iterable[RequirementStatus]) -> RequirementStatus:
    """The status of a document, from the statuses of its tests (SRS-FTR-013)."""
    return min(statuses, key=_REQUIREMENT_ORDER.index)


# SRS-TP-005 and SRS-TP-006
TEST_POINT_FLOW: Mapping[TestPointStatus, frozenset[TestPointStatus]] = {
    TestPointStatus.PLANNED: frozenset({TestPointStatus.READY}),
    TestPointStatus.READY: frozenset({TestPointStatus.SCHEDULED, TestPointStatus.PLANNED}),
    TestPointStatus.SCHEDULED: frozenset(
        {TestPointStatus.FLOWN, TestPointStatus.READY, TestPointStatus.PLANNED}
    ),
    # Flown goes back to Ready or Planned while more good runs are required.
    TestPointStatus.FLOWN: frozenset(
        {TestPointStatus.CLEARED, TestPointStatus.READY, TestPointStatus.PLANNED}
    ),
    TestPointStatus.CLEARED: frozenset(),
}

# SRS-HA-009. An approved FTHA never changes: an edit creates a new revision (SRS-HA-012).
FTHA_FLOW: Mapping[FthaStatus, frozenset[FthaStatus]] = {
    FthaStatus.DRAFT: frozenset({FthaStatus.SUBMITTED}),
    FthaStatus.SUBMITTED: frozenset({FthaStatus.APPROVED, FthaStatus.REJECTED}),
    FthaStatus.REJECTED: frozenset({FthaStatus.DRAFT}),
    FthaStatus.APPROVED: frozenset(),
}


def check_transition[S: StrEnum](flow: Mapping[S, frozenset[S]], current: S, new: S) -> None:
    """Raise InvalidTransitionError unless the flow allows current -> new."""
    if new not in flow[current]:
        raise InvalidTransitionError(current, new)
