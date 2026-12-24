"""Techniques for air data calibration, propeller drag and dives, with starter hazards.

Like the first starter hazards, these are generic and written from general knowledge. They
are a starting point for a hazard analysis, not a complete or approved list.
"""

from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

_TECHNIQUES = (
    ("CAL", "Air data calibration", "Position error of the pitot-static system"),
    ("PROP", "Propeller drag and zero thrust", "Feathered and windmilling propeller drag"),
    ("DIVE", "High-speed descent and dive", "Behaviour up to the maximum and dive speeds"),
)

# Technique, hazard, causes, effects, mitigations, emergency procedures, severity, probability.
_HAZARDS = (
    (
        "CAL", "Flight into terrain or obstacles during a low fly-by",
        "Low height; attention on the instruments; turbulence; birds",
        "Loss of the aircraft and crew",
        "Good visibility and light wind; surveyed track without obstacles; minimum height "
        "briefed; one pilot looks outside only; build down in height",
        "Climb away with maximum power; stop the run at the briefed minimum height", 5, "D",
    ),
    (
        "CAL", "Trailing cone or its line fails or strikes the aircraft",
        "Line instability; wrong length; damage during takeoff; high speed with the cone out",
        "Damage to the tail or a control surface; objects falling to the ground",
        "Inspect before flight; speed limits for the cone; chase aircraft or camera; avoid "
        "populated areas",
        "Slow down; do a control check at a safe altitude; release the cone over a clear area",
        4, "D",
    ),
    (
        "PROP", "Loss of control with one engine inoperative",
        "Speed below the minimum control speed; high power on the other engine; late rudder",
        "Departure from controlled flight; loss of altitude",
        "Minimum altitude and speed margin above the minimum control speed; build down in speed; "
        "recovery briefed",
        "Reduce power on the operating engine; lower the nose; recover speed", 5, "D",
    ),
    (
        "PROP", "Engine does not restart or propeller does not unfeather",
        "Outside the restart envelope; cold engine; unfeathering system failure",
        "Return and landing on one engine",
        "Stay in the restart envelope and near a suitable airfield; check the restart first; "
        "weight allows level flight on one engine",
        "Follow the engine inoperative procedure; land at the nearest suitable airfield", 3, "C",
    ),
    (
        "PROP", "Excessive drag from an unfeathered propeller",
        "Auto-feather switched off; blade at the low pitch stop; propeller control failure",
        "Large yaw; loss of climb performance",
        "Enough altitude for a descent; briefed speed and bank limits; feather system checked",
        "Feather the propeller; lower the nose to keep the briefed speed", 4, "D",
    ),
    (
        "DIVE", "Flutter or structural failure",
        "Speed above the cleared envelope; low damping; damage or play in a control surface",
        "Loss of the aircraft",
        "Ground vibration test and flutter analysis complete; small speed steps; damping "
        "checked by telemetry before each step; parachutes and escape briefed",
        "Reduce power and slow down gently; avoid abrupt control inputs; leave the aircraft if "
        "control is lost", 5, "D",
    ),
    (
        "DIVE", "Exceeding the dive speed or the load factor limit",
        "Late recovery; steep dive; high stick force or trim change; abrupt pull-out",
        "Structural damage",
        "Dive angle and recovery altitude briefed; speed and load factor called out; smooth "
        "pull-out within the limit",
        "Reduce power; recover smoothly within the load factor limit; land and inspect", 5, "D",
    ),
    (
        "DIVE", "Propeller overspeed",
        "Governor failure; rapid speed increase",
        "Propeller or engine damage; high drag",
        "Governor and overspeed protection checked; propeller speed monitored; limits briefed",
        "Reduce power and speed; feather if the speed stays above the limit", 4, "D",
    ),
)  # fmt: skip


def upgrade() -> None:
    connection = op.get_bind()
    technique = sa.table("technique", *map(sa.column, ("code", "name", "description")))
    op.bulk_insert(
        technique,
        [{"code": code, "name": name, "description": text} for code, name, text in _TECHNIQUES],
    )
    metadata = sa.MetaData()
    hazard = sa.Table("hazard", metadata, autoload_with=connection)
    tag = sa.Table("hazard_tag", metadata, autoload_with=connection)
    now = datetime.now(UTC).replace(tzinfo=None)
    # The user may have added hazards, so the numbers go on from the last one.
    last = connection.scalar(sa.select(sa.func.max(hazard.c.hl_number))) or 0
    for number, item in enumerate(_HAZARDS, start=last + 1):
        code, description, causes, effects, mitigations, emergency, severity, probability = item
        result = connection.execute(
            hazard.insert().values(
                hl_number=number,
                version=1,
                description=description,
                causes=causes,
                effects=effects,
                mitigations=mitigations,
                emergency_procedures=emergency,
                default_severity=severity,
                default_probability=probability,
                active=True,
                created_at=now,
                created_by="FTMS",
                updated_at=now,
                updated_by="FTMS",
            )
        )
        [hazard_id] = result.inserted_primary_key or [None]
        connection.execute(
            tag.insert().values(hazard_id=hazard_id, tag_type="technique", tag_value=code)
        )
