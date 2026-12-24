import pytest

from ftms.domain.errors import ValidationError
from ftms.domain.people import Actor, Role
from ftms.services.inputs import LimitsInput, ProgramInput, RequirementInput, build


def problems(model, **values):
    with pytest.raises(ValidationError) as error:
        build(model, **values)
    return error.value.problems


def test_SRS_PRG_001_every_missing_field_is_named():
    assert problems(ProgramInput, name="  ", aircraft_type="DX-1", aircraft_serial="") == (
        "Program name is required.",
        "Serial or registration is required.",
    )


@pytest.mark.parametrize("text", ["abc", "35,000", "nan", "inf"])
def test_text_that_is_not_a_number_is_rejected(text):
    [problem] = problems(LimitsInput, vmo_kcas=text)
    assert problem == "Vmo must be a number, for example 35000 or 0.78."


@pytest.mark.parametrize(
    ("values", "message"),
    [
        (
            {"min_weight_kg": 2, "max_weight_kg": 1},
            "Minimum weight is greater than maximum weight.",
        ),
        ({"nz_min": 3, "nz_max": -1}, "Minimum load factor is greater than maximum load factor."),
        ({"vmo_kcas": 0}, "Vmo must be greater than 0."),
    ],
)
def test_SRS_PRG_003_impossible_limits_are_rejected(values, message):
    assert problems(LimitsInput, **values) == (message,)


def test_SRS_FTR_001_test_conditions_are_optional(ftr_required):
    content = build(RequirementInput, **ftr_required)
    assert (content.alt_min_m, content.speed_max, content.weight_kg) == (None, None, None)
    assert (content.cg_pct_mac, content.configuration_id, content.cert_reference) == (
        None,
        None,
        "",
    )


def test_SRS_FTR_001_every_other_field_is_required(ftr_required):
    for name in ftr_required:
        [problem] = problems(RequirementInput, **{**ftr_required, name: None})
        assert problem.endswith("is required.")


def test_actor_needs_a_name():
    with pytest.raises(ValidationError):
        Actor("  ", Role.FTE)
