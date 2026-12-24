import pytest

from ftms.domain.atmosphere import mach_to_kcas, pressure_ratio, speed_limit_kcas


# Static pressure in Pa from the published ISA tables.
@pytest.mark.parametrize(
    ("altitude_m", "pressure_pa"),
    [(0, 101325), (5000, 54020), (11000, 22632), (15000, 12045), (20000, 5475)],
)
def test_pressure_matches_the_standard_atmosphere(altitude_m, pressure_pa):
    assert pressure_ratio(altitude_m) * 101325 == pytest.approx(pressure_pa, rel=1e-3)


def test_SRS_TP_007_mach_to_kcas():
    # At sea level, calibrated and true airspeed are the same.
    assert mach_to_kcas(0.5, 0) == pytest.approx(0.5 * 661.4786)
    # 300 KCAS and Mach 0.78 meet near 29,300 ft, the usual climb crossover altitude.
    assert mach_to_kcas(0.78, 29_314 * 0.3048) == pytest.approx(300, abs=1)
    assert mach_to_kcas(0.8, 21_000) is None
    assert mach_to_kcas(1.2, 5000) is None


def test_SRS_TP_007_the_lower_speed_limit_counts():
    assert speed_limit_kcas(340, 0.82, 0) == 340
    assert speed_limit_kcas(340, 0.82, 12_000) == mach_to_kcas(0.82, 12_000)
    assert speed_limit_kcas(340, None, 12_000) == 340
    assert speed_limit_kcas(None, None, 0) is None
