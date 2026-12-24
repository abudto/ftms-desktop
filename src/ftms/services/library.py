"""The hazard library: test techniques and reusable hazards (SRS section 3.5)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from ftms.data.library_models import HazardHistoryRow, HazardRow, HazardTagRow, TechniqueRow
from ftms.domain.envelope import Region
from ftms.domain.errors import NotFoundError, ValidationError
from ftms.domain.people import Actor
from ftms.domain.risk import Probability, Severity
from ftms.services import audit
from ftms.services.inputs import LibraryHazardInput

# Field of the input, and the tag type it is stored as.
_TAGS = {
    "techniques": "technique",
    "regions": "region",
    "phases": "phase",
    "categories": "category",
    "systems": "system",
}
_TEXTS = ("description", "causes", "effects", "mitigations", "emergency_procedures")
ALL_TECHNIQUES = "ALL"


@dataclass(frozen=True)
class Technique:
    code: str
    name: str


@dataclass(frozen=True)
class LibraryHazard:
    id: int
    number: str
    version: int
    description: str
    causes: str
    effects: str
    mitigations: str
    emergency_procedures: str
    severity: Severity
    probability: Probability
    active: bool
    techniques: tuple[str, ...]
    regions: tuple[str, ...]
    phases: tuple[str, ...]
    categories: tuple[str, ...]
    systems: tuple[str, ...]


@dataclass(frozen=True)
class Suggestion:
    hazard: LibraryHazard
    reasons: tuple[str, ...]


class LibraryService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def techniques(self) -> list[Technique]:
        with self._sessions() as session:
            rows = session.scalars(select(TechniqueRow).order_by(TechniqueRow.name))
            return [Technique(row.code, row.name) for row in rows]

    def hazards(self, include_retired: bool = False) -> list[LibraryHazard]:
        query = select(HazardRow).options(selectinload(HazardRow.tags)).order_by(HazardRow.id)
        if not include_retired:
            query = query.where(HazardRow.active)
        with self._sessions() as session:
            return [_hazard(row) for row in session.scalars(query)]

    def add(self, content: LibraryHazardInput, actor: Actor) -> int:
        with self._sessions.begin() as session:
            _check_techniques(session, content)
            last = session.scalar(select(func.max(HazardRow.hl_number)))
            row = HazardRow(
                hl_number=(last or 0) + 1, version=1, active=True, **audit.created(actor)
            )
            _fill(row, content)
            session.add(row)
            session.flush()
            return row.id

    def update(self, hazard_id: int, content: LibraryHazardInput, actor: Actor) -> None:
        """Save a new version and keep the old one. Copies in analyses stay (SRS-HL-004)."""
        with self._sessions.begin() as session:
            row = _active(session, hazard_id)
            _check_techniques(session, content)
            old = content_of(_hazard(row))
            if content == old:
                raise ValidationError("Nothing was changed.")
            session.add(
                HazardHistoryRow(
                    hazard_id=row.id,
                    version=row.version,
                    snapshot_json=old.model_dump_json(),
                    changed_by=actor.name,
                    changed_at=datetime.now(UTC),
                )
            )
            _fill(row, content)
            row.version += 1
            audit.mark_updated(row, actor)

    def retire(self, hazard_id: int, actor: Actor) -> None:
        """Stop suggesting a hazard. It stays stored (SRS-HL-005)."""
        with self._sessions.begin() as session:
            row = _active(session, hazard_id)
            row.active = False
            audit.mark_updated(row, actor)


def content_of(hazard: LibraryHazard) -> LibraryHazardInput:
    return LibraryHazardInput.model_validate(hazard)


def suggest(
    hazards: Iterable[LibraryHazard],
    technique_code: str,
    point_regions: Iterable[dict[Region, bool | None]],
) -> list[Suggestion]:
    """Hazards that match, with the reason. Technique matches come first (SRS-HL-003)."""
    points = list(point_regions)
    by_technique, by_region = [], []
    for hazard in hazards:
        if technique_code in hazard.techniques:
            by_technique.append(Suggestion(hazard, (f"Technique: {technique_code}",)))
        elif ALL_TECHNIQUES in hazard.techniques:
            reasons = _region_reasons(hazard, points)
            if reasons:
                by_region.append(Suggestion(hazard, reasons))
    by_region.sort(key=lambda item: -len(item.reasons))
    return by_technique + by_region


def _region_reasons(
    hazard: LibraryHazard, points: list[dict[Region, bool | None]]
) -> tuple[str, ...]:
    if not hazard.regions:
        return ("All techniques",)
    reasons = []
    for name in hazard.regions:
        found = [point[Region(name)] for point in points]
        if True in found:
            reasons.append(f"Region: {name.lower()}")
        elif None in found:
            reasons.append(f"Region unknown: {name.lower()}")
    return tuple(reasons)


def _active(session: Session, hazard_id: int) -> HazardRow:
    row = session.get(HazardRow, hazard_id)
    if row is None:
        raise NotFoundError("This library hazard does not exist.")
    if not row.active:
        raise ValidationError("This library hazard is retired, so it cannot change.")
    return row


def _check_techniques(session: Session, content: LibraryHazardInput) -> None:
    known = {*session.scalars(select(TechniqueRow.code)), ALL_TECHNIQUES}
    if not set(content.techniques) <= known:
        raise ValidationError("Choose techniques from the list.")


def _fill(row: HazardRow, content: LibraryHazardInput) -> None:
    for name in _TEXTS:
        setattr(row, name, getattr(content, name))
    row.default_severity = int(content.severity)
    row.default_probability = content.probability.value
    wanted = {(kind, value) for name, kind in _TAGS.items() for value in getattr(content, name)}
    for tag in list(row.tags):
        if (tag.tag_type, tag.tag_value) not in wanted:
            row.tags.remove(tag)
    stored = {(tag.tag_type, tag.tag_value) for tag in row.tags}
    for kind, value in sorted(wanted - stored):
        row.tags.append(HazardTagRow(tag_type=kind, tag_value=str(value)))


def _hazard(row: HazardRow) -> LibraryHazard:
    def tags(kind: str) -> tuple[str, ...]:
        return tuple(sorted(tag.tag_value for tag in row.tags if tag.tag_type == kind))

    return LibraryHazard(
        id=row.id,
        number=f"HL-{row.hl_number:04d}",
        version=row.version,
        description=row.description,
        causes=row.causes,
        effects=row.effects,
        mitigations=row.mitigations,
        emergency_procedures=row.emergency_procedures,
        severity=Severity(row.default_severity),
        probability=Probability(row.default_probability),
        active=row.active,
        techniques=tags("technique"),
        regions=tags("region"),
        phases=tags("phase"),
        categories=tags("category"),
        systems=tags("system"),
    )
