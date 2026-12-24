import pytest

from ftms.domain.envelope import Region, regions
from ftms.domain.requirements import SpeedType

LIMITS = {"stall_speed_kcas": 100, "vmo_kcas": 340, "mmo": 0.82, "max_alt_m": 12000}


@pytest.mark.parametrize(
    ("altitude", "speed", "kind", "expected"),
    [
        (3000, 129, SpeedType.KCAS, (True, False, False)),
        (3000, 131, SpeedType.KCAS, (False, False, False)),
        (3000, 307, SpeedType.KCAS, (False, True, False)),
        (9700, 0.75, SpeedType.MACH, (False, True, True)),
        (None, 120, SpeedType.KCAS, (True, None, None)),  # Mach is unknown without an altitude
        (None, 0.8, SpeedType.MACH, (None, True, None)),
        (3000, None, SpeedType.KCAS, (None, None, False)),
    ],
)
def test_SRS_HL_003_regions(altitude, speed, kind, expected):
    found = regions(altitude, speed, kind, **LIMITS)
    assert tuple(found[region] for region in Region) == expected


def test_SRS_HL_003_regions_are_unknown_without_limits():
    found = regions(3000, 200, SpeedType.KCAS, **dict.fromkeys(LIMITS))
    assert set(found.values()) == {None}
