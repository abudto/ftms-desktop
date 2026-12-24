"""Controlled lists used by test points (SRS-TP-002)."""

from enum import StrEnum


class WeightLabel(StrEnum):
    LIGHT = "Light"
    MID = "Mid"
    HEAVY = "Heavy"


class CgLabel(StrEnum):
    FORWARD = "Fwd"
    MID = "Mid"
    AFT = "Aft"
