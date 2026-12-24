from itertools import product

import pytest

from ftms.domain.errors import InvalidTransitionError
from ftms.domain.statuses import (
    FTHA_FLOW,
    REQUIREMENT_FLOW,
    TEST_POINT_FLOW,
    check_transition,
)

# Written out from the SRS, separately from the code, so a wrong table is caught.
REQUIREMENT_ALLOWED = {
    ("Submitted", "Under review"),
    ("Under review", "Accepted"),
    ("Under review", "Returned"),
    ("Returned", "Submitted"),
    ("Accepted", "Planned"),
    ("Planned", "Satisfied"),
}
TEST_POINT_ALLOWED = {
    ("Planned", "Ready"),
    ("Ready", "Scheduled"),
    ("Ready", "Planned"),
    ("Scheduled", "Flown"),
    ("Scheduled", "Ready"),
    ("Scheduled", "Planned"),
    ("Flown", "Cleared"),
    ("Flown", "Ready"),
    ("Flown", "Planned"),
}
FTHA_ALLOWED = {
    ("Draft", "Submitted"),
    ("Submitted", "Approved"),
    ("Submitted", "Rejected"),
    ("Rejected", "Draft"),
}


def assert_flow_allows_only(flow, allowed):
    for current, new in product(flow, repeat=2):
        if (current.value, new.value) in allowed:
            check_transition(flow, current, new)
        else:
            with pytest.raises(InvalidTransitionError):
                check_transition(flow, current, new)


def test_SRS_FTR_003_requirement_flow():
    assert_flow_allows_only(REQUIREMENT_FLOW, REQUIREMENT_ALLOWED)


def test_SRS_TP_005_test_point_flow():
    assert_flow_allows_only(TEST_POINT_FLOW, TEST_POINT_ALLOWED)


def test_SRS_HA_009_ftha_flow():
    assert_flow_allows_only(FTHA_FLOW, FTHA_ALLOWED)


def test_error_message_names_both_statuses():
    error = InvalidTransitionError("Draft", "Approved")
    assert str(error) == "Cannot change status from Draft to Approved."
