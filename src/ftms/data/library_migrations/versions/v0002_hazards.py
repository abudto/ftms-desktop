"""Library hazards with their tags, and the starter hazards.

The starter hazards are generic and written from general knowledge. They are a starting
point for a hazard analysis, not a complete or approved list.
"""

from datetime import UTC, datetime
from typing import NamedTuple

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


class _Hazard(NamedTuple):
    description: str
    techniques: str  # codes separated by spaces, or ALL
    severity: int
    probability: str
    causes: str
    effects: str
    mitigations: str
    emergency: str
    regions: tuple[str, ...] = ()
    phases: tuple[str, ...] = ()
    systems: tuple[str, ...] = ()


_LOW, _FAST, _HIGH = "Low speed", "High speed", "High altitude"

_STARTER = (
    _Hazard(
        "Departure from controlled flight or unintended spin", "STALL", 5, "D",
        "Sideslip at the stall; asymmetric thrust; aggravated control input; aft CG",
        "Loss of control; large altitude loss",
        "Approach the test in small steps; minimum entry altitude; coordinated flight; "
        "forward CG first; spin recovery briefed",
        "Recover with the flight manual procedure; leave the aircraft or stop the test at the "
        "briefed minimum altitude",
        phases=("Manoeuvring",), systems=("Flight controls",),
    ),
    _Hazard(
        "Engine flameout or surge at high angle of attack", "STALL", 4, "D",
        "Disturbed inlet flow; rapid throttle movement",
        "Loss of thrust; asymmetric thrust close to the stall",
        "Smooth throttle movement; test inside the relight envelope; ignition on if permitted",
        "Lower the nose; follow the engine failure and relight procedures",
        phases=("Manoeuvring",), systems=("Engine",),
    ),
    _Hazard(
        "Excessive altitude loss during stall recovery", "STALL", 4, "C",
        "Late recovery; secondary stall; low thrust",
        "Reduced terrain clearance",
        "Minimum entry altitude; recovery at the briefed cue; altitude calls by the FTE",
        "Prioritise recovery to safe airspeed; stop the test below the minimum altitude",
        phases=("Manoeuvring",),
    ),
    _Hazard(
        "Exceeding Vmo or Mmo during acceleration", "ACCEL LEVEL", 3, "C",
        "High thrust near the end of the run; late thrust reduction; gust",
        "Structural overload; high speed buffet",
        "Briefed end speed with margin; speed calls; build up from lower altitude",
        "Reduce thrust; raise the nose gently; inspect the aircraft after landing",
        phases=("Cruise",), systems=("Airframe",),
    ),
    _Hazard(
        "Engine limit exceeded at sustained high thrust", "ACCEL CLIMB", 3, "C",
        "Long time at maximum thrust; hot day",
        "Engine damage; thrust loss",
        "Monitor engine parameters; respect time limits; cool down between runs",
        "Reduce thrust; follow the engine exceedance procedure",
        phases=("Climb", "Cruise"), systems=("Engine",),
    ),
    _Hazard(
        "Traffic conflict during repeated climbs and descents", "CLIMB", 5, "D",
        "Repeated altitude changes in shared airspace",
        "Mid-air collision",
        "Reserved airspace or block altitude; traffic advisory service; lookout duties assigned",
        "Follow collision avoidance guidance; stop the test",
        phases=("Climb",),
    ),
    _Hazard(
        "Low airspeed during a slow climb", "CLIMB", 4, "C",
        "Target speed close to the stall; thrust loss; turbulence",
        "Unintended stall",
        "Minimum speed margin; fly higher speeds first; speed calls",
        "Lower the nose; accelerate to a safe speed",
        phases=("Climb",),
    ),
    _Hazard(
        "Engine failure during takeoff", "TO", 5, "D",
        "Engine fault; ingestion of debris or birds",
        "Loss of directional control; runway overrun; reduced climb",
        "Runway length margin; crosswind limit; decision speeds briefed; rescue service on alert",
        "Reject before V1; continue after V1 with the flight manual procedure",
        phases=("Takeoff",), systems=("Engine",),
    ),
    _Hazard(
        "Tail strike", "TO LDG", 3, "C",
        "Early or fast rotation; high flare; low speed",
        "Damage to the aft fuselage",
        "Briefed pitch limit; build up in rotation rate and speed; pitch calls",
        "Stop the test; follow the tail strike procedure; inspect before the next flight",
        phases=("Takeoff", "Landing"), systems=("Airframe",),
    ),
    _Hazard(
        "Runway excursion", "TO LDG", 4, "D",
        "Crosswind; wet runway; asymmetric braking; long landing",
        "Aircraft damage; injury",
        "Runway length and wind limits; dry runway for performance points; go-around criteria",
        "Maintain directional control; evacuate if needed",
        phases=("Takeoff", "Landing"), systems=("Landing gear",),
    ),
    _Hazard(
        "Hot brakes, tyre failure or wheel fire", "TO LDG", 4, "C",
        "Repeated maximum braking; short cooling time",
        "Tyre burst; fire; injury to ground crew",
        "Brake temperature limits; cooling time between runs; rescue service on alert",
        "Stop clear of others; approach wheels from front or rear only; follow the fire procedure",
        phases=("Takeoff", "Landing"), systems=("Brakes",),
    ),
    _Hazard(
        "Hard landing", "LDG", 3, "C",
        "High sink rate; low approach speed; late flare",
        "Landing gear or structural damage",
        "Build up in approach speed and sink rate; go-around criteria; sink rate calls",
        "Go around if unstable; inspect after a hard landing",
        phases=("Landing",), systems=("Landing gear",),
    ),
    _Hazard(
        "Fuel imbalance or low fuel during long stabilised points", "LEVEL", 3, "D",
        "Long test time; uneven fuel feed",
        "Lateral trim change; early end of the flight",
        "Minimum fuel for return; regular fuel checks; imbalance limit",
        "Balance fuel; end the test and return",
        phases=("Cruise",), systems=("Fuel",),
    ),
    _Hazard(
        "Loss of a system under test", "SYS", 3, "C",
        "Fault inserted on purpose; unexpected system behaviour",
        "Reduced capability; higher workload",
        "Test on the ground first; independent backup available; visual conditions",
        "Restore the system to normal; use the backup; end the test",
        systems=("System under test",),
    ),
    _Hazard(
        "Injury to ground crew during system checks", "SYS", 4, "D",
        "Moving surfaces; propeller or jet blast; energised systems",
        "Serious injury",
        "Safety area; one person in charge; headset contact; surfaces clear before power on",
        "Stop the test; shut down; call for medical help",
        phases=("Ground",),
    ),
    _Hazard(
        "Unintended stall", "ALL", 4, "D",
        "Low speed margin; distraction; turbulence",
        "Loss of control; altitude loss",
        "Minimum speed briefed; one pilot flies at all times; speed calls",
        "Lower the nose; recover with the flight manual procedure",
        regions=(_LOW,),
    ),
    _Hazard(
        "Flutter or high speed vibration", "ALL", 5, "E",
        "Flight close to the speed limit; control surface free play",
        "Structural failure",
        "Stay inside the cleared envelope; build up in speed; stop at any unusual vibration",
        "Reduce speed smoothly; avoid large control inputs; land as soon as practical",
        regions=(_FAST,), systems=("Airframe",),
    ),
    _Hazard(
        "Loss of cabin pressure and hypoxia", "ALL", 5, "E",
        "Pressurisation or seal failure",
        "Incapacitated crew",
        "Oxygen system checked before flight; oxygen briefing; crew cross-checks",
        "Oxygen on; emergency descent",
        regions=(_HIGH,), systems=("Pressurisation", "Oxygen"),
    ),
    _Hazard(
        "Bird strike", "ALL", 4, "D",
        "Flight at low altitude; seasonal bird activity",
        "Engine or windshield damage",
        "Check bird activity; limit time at low altitude",
        "Fly the aircraft; assess damage; land as soon as practical",
    ),
    _Hazard(
        "Mid-air collision", "ALL", 5, "E",
        "Attention inside the cockpit during test points; other traffic",
        "Loss of the aircraft",
        "Suitable airspace; traffic service; one crew member keeps lookout",
        "Take avoiding action; stop the test",
    ),
)  # fmt: skip


def _stamps() -> list[sa.Column[str] | sa.Column[datetime]]:
    return [
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by", sa.String(), nullable=False),
    ]


def upgrade() -> None:
    hazard = op.create_table(
        "hazard",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("hl_number", sa.Integer(), nullable=False, unique=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("causes", sa.String(), nullable=False),
        sa.Column("effects", sa.String(), nullable=False),
        sa.Column("mitigations", sa.String(), nullable=False),
        sa.Column("emergency_procedures", sa.String(), nullable=False),
        sa.Column("default_severity", sa.Integer(), nullable=False),
        sa.Column("default_probability", sa.String(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        *_stamps(),
    )
    tag = op.create_table(
        "hazard_tag",
        sa.Column("hazard_id", sa.Integer(), sa.ForeignKey("hazard.id"), primary_key=True),
        sa.Column("tag_type", sa.String(), primary_key=True),
        sa.Column("tag_value", sa.String(), primary_key=True),
    )
    op.create_table(
        "hazard_history",
        sa.Column("hazard_id", sa.Integer(), sa.ForeignKey("hazard.id"), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("snapshot_json", sa.String(), nullable=False),
        sa.Column("changed_by", sa.String(), nullable=False),
        sa.Column("changed_at", sa.DateTime(), nullable=False),
    )
    now = datetime.now(UTC).replace(tzinfo=None)
    stamps = dict(created_at=now, created_by="FTMS", updated_at=now, updated_by="FTMS")
    op.bulk_insert(
        hazard,
        [
            {
                "id": number,
                "hl_number": number,
                "version": 1,
                "description": item.description,
                "causes": item.causes,
                "effects": item.effects,
                "mitigations": item.mitigations,
                "emergency_procedures": item.emergency,
                "default_severity": item.severity,
                "default_probability": item.probability,
                "active": True,
                **stamps,
            }
            for number, item in enumerate(_STARTER, start=1)
        ],
    )
    op.bulk_insert(
        tag,
        [
            {"hazard_id": number, "tag_type": kind, "tag_value": value}
            for number, item in enumerate(_STARTER, start=1)
            for kind, values in (
                ("technique", item.techniques.split()),
                ("region", item.regions),
                ("phase", item.phases),
                ("system", item.systems),
            )
            for value in values
        ],
    )
