import pytest

from ftms.domain.units import Quantity, UnitSystem, format_quantity, from_si, to_si


@pytest.mark.parametrize(
    ("quantity", "shown", "stored"),
    [(Quantity.ALTITUDE, 35000, 10668), (Quantity.WEIGHT, 1000, 453.59237)],
)
def test_SRS_DATA_004_imperial_values_convert_to_si_and_back(quantity, shown, stored):
    assert to_si(shown, quantity, UnitSystem.IMPERIAL) == pytest.approx(stored)
    assert from_si(stored, quantity, UnitSystem.IMPERIAL) == pytest.approx(shown)


def test_SRS_PRG_005_values_are_shown_in_the_program_units():
    assert format_quantity(10668, Quantity.ALTITUDE, UnitSystem.IMPERIAL) == "35,000 ft"
    assert format_quantity(10668, Quantity.ALTITUDE, UnitSystem.SI) == "10,668 m"
