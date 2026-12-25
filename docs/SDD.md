# Software Design Document (SDD): Phase 1

**Project:** Flight Test Management System (FTMS), desktop app
**Owner:** Achmad Budi Utomo
**Version:** 1.3 (draft)
**Date:** 2026-12-25
**Status:** Version 1.2 approved by owner, 2026-12-24. Version 1.3 changes await the owner's review
**Parent documents:** `PRD.md`, `SRS.md`

---

## 1. Purpose

This document describes **how** FTMS Phase 1 is built: architecture, modules, data model, key mechanisms and design decisions. Section references such as SRS-HA-012 point to `SRS.md`.

## 2. Design principles

1. **One source of truth.** Every document (cards, sequence, FTHA, report, traceability) is generated from the database. Nothing is typed twice.
2. **Rules live in one place.** Status flows and the safety gate are enforced in the service layer, never in the UI, so they are testable without the UI and cannot be bypassed by a screen.
3. **Safety records are never rewritten.** Approved FTHAs, flight logs and the audit log are append-only or revised, never edited in place.
4. **Testable first.** The core has no Qt dependency, so it can be tested with plain `pytest`.
5. **Small and readable.** Plain Python, standard libraries where possible. The code should be easy for a reviewer on GitHub to follow.

## 3. Technology stack

| Area | Choice | Reason |
|---|---|---|
| Language | Python 3.12 | Owner's language; strong data/ML ecosystem for Phase 2 |
| UI | PySide6 (Qt 6) | Native look on Windows and macOS; tables, docking, plots; LGPL licence |
| Plots | pyqtgraph | Fast, interactive, embeds in Qt; good for flight data in Phase 2 |
| Database | SQLite | Single file, no server, built into Python |
| ORM / migrations | SQLAlchemy 2.0 + Alembic | Typed models, safe schema changes as the project grows |
| Validation | Pydantic v2 | Clear validation of form input and imports |
| PDF | ReportLab (platypus) | Precise, repeatable page layout for kneeboard cards; no browser engine needed |
| Reading PDFs | pdfplumber | Reads tables with ruled lines cell by cell |
| Tests | pytest, pytest-qt | Core tests without UI; a few UI smoke tests |
| Lint / format / types | Ruff, mypy | Consistent, reviewable code |
| Environment | uv | Fast, reproducible environments on both OSes |
| Packaging | PyInstaller | Mature for PySide6; builds `.exe` (Windows) and `.app` (macOS) |
| CI | GitHub Actions | Tests on Windows and macOS; builds both installers |

## 4. Architecture

Layered architecture. Each layer only calls the one below it.

```
┌──────────────────────────────────────────────┐
│ UI layer (PySide6)                           │  windows, forms, tables, plots
│   ftms/ui/                                   │
├──────────────────────────────────────────────┤
│ Service layer (no Qt)                        │  workflows, status flows,
│   ftms/services/                             │  safety gate, hazard matching
├──────────────────────────────────────────────┤
│ Document layer (no Qt)                       │  sequence + cards, FTHA, post-flight
│   ftms/documents/                            │  report, CSV export
├──────────────────────────────────────────────┤
│ Data layer                                   │  SQLAlchemy models, repositories,
│   ftms/data/                                 │  three databases, migrations
└──────────────────────────────────────────────┘
        │                         │
   ftms.db (program)     hazard_library.db, crew.db
```

- The **UI** shows data and collects input. It calls services and never touches the database directly.
- **Services** hold all business rules: status transitions, the safety gate, hazard matching, risk calculation and audit logging. A rule violation raises a domain error (e.g. `SafetyGateError`) that the UI shows as a message.
- The **document layer** turns service data into PDFs and CSV files, and reads the engineering team's requirement PDFs.
- The **data layer** defines the tables and manages the three database connections.

## 5. Project structure

```
FTMS_desktop_app/
├── CLAUDE.md                  # instructions for Claude Code
├── README.md
├── pyproject.toml             # dependencies, ruff, mypy, pytest config
├── docs/
│   ├── PRD.md
│   ├── SRS.md
│   ├── SDD.md
│   └── RTM.md                 # written by tools/rtm.py
├── tools/rtm.py               # builds the RTM from the SRS and the tests
├── src/ftms/
│   ├── __main__.py            # entry point: python -m ftms
│   ├── app.py                 # creates QApplication and main window
│   ├── config.py              # paths, settings
│   ├── domain/                # enums, status flows, risk matrix, errors (pure Python)
│   │   ├── statuses.py
│   │   ├── risk.py
│   │   ├── units.py
│   │   ├── envelope.py        # envelope regions for hazard matching
│   │   ├── people.py          # "acting as" name and role
│   │   ├── atmosphere.py      # Mach to KCAS, for limits and the envelope plot
│   │   └── errors.py
│   ├── data/
│   │   ├── program_models.py  # tables in ftms.db
│   │   ├── library_models.py  # tables in hazard_library.db
│   │   ├── crew_models.py     # tables in crew.db
│   │   ├── session.py         # engines and sessions for all databases
│   │   ├── migrations/        # Alembic, program database
│   │   ├── library_migrations/ # Alembic, hazard library
│   │   └── crew_migrations/   # Alembic, crew
│   ├── services/
│   │   ├── container.py       # opens the databases and creates the services
│   │   ├── aircraft.py        # aircraft list, shared by all programs
│   │   ├── crew.py            # crew list
│   │   ├── programs.py
│   │   ├── overview.py        # counts and latest activity of a program
│   │   ├── requirements.py
│   │   ├── requirement_import.py # proposed test points from a requirement document
│   │   ├── test_points.py
│   │   ├── test_matrix.py     # points and conditions side by side
│   │   ├── library.py         # techniques, library hazards, suggestions
│   │   ├── limits.py          # checks against program limits
│   │   ├── risk.py            # risk matrix of a program
│   │   ├── coverage.py        # which FTHA covers a point; the safety gate
│   │   ├── hazards.py         # FTHA workflow and revisions, copy-on-select
│   │   ├── conditions.py      # test conditions as text
│   │   ├── test_cards.py      # create cards from test points
│   │   ├── sequencing.py      # flights, sequences of cards, build-up checks
│   │   ├── flight_log.py      # results, entries, closing a flight
│   │   ├── traceability.py
│   │   ├── sample.py          # synthetic demo program, made with the services
│   │   ├── backup.py
│   │   └── audit.py
│   ├── documents/
│   │   ├── layout.py          # page frame, tables and text styles
│   │   ├── sequence_pdf.py    # sequence summary + all its test cards
│   │   ├── ftha_pdf.py
│   │   ├── post_flight_report.py
│   │   ├── csv_export.py
│   │   └── requirement_reader.py # reads requirement PDFs
│   └── ui/
│       ├── main_window.py
│       ├── theme.py           # light theme, status and risk colours, app icon
│       ├── assets/            # app icon: SVG source, PNG, ICO (Windows), ICNS (macOS)
│       ├── views/             # one module per workflow screen
│       └── widgets/           # envelope plot, forms, record tables, file export
├── tests/
│   ├── domain/
│   ├── services/
│   ├── documents/
│   └── ui/                    # a few smoke tests
└── .github/workflows/         # CI: test + build on Windows and macOS
```

## 6. Domain design

### 6.1 Status flows

Each status flow is a table of allowed transitions in `domain/statuses.py`. A single function checks every change:

```python
REQUIREMENT_TRANSITIONS = {
    ReqStatus.SUBMITTED:    {ReqStatus.UNDER_REVIEW},
    ReqStatus.UNDER_REVIEW: {ReqStatus.ACCEPTED, ReqStatus.RETURNED},
    ReqStatus.RETURNED:     {ReqStatus.SUBMITTED},
    ReqStatus.ACCEPTED:     {ReqStatus.PLANNED},
    ReqStatus.PLANNED:      {ReqStatus.SATISFIED},
    ReqStatus.SATISFIED:    set(),
}

def check_transition(table, current, new):
    if new not in table[current]:
        raise InvalidTransitionError(current, new)
```

The same pattern is used for test points (SRS-TP-005), FTHAs (SRS-HA-009) and flights. Every successful change writes an audit record (SRS-DATA-002).

### 6.2 Test point status (SRS-TP-005)

| From | Event | To |
|---|---|---|
| Planned | FTHA approved | Ready |
| Ready | Its card is added to a sequence | Scheduled |
| Scheduled | Its card is removed from the sequence | Ready |
| Scheduled | Logged as Good | Flown |
| Flown | FTE confirms the result, all required good runs done | Cleared |
| Flown | FTE confirms the result, more good runs required | Ready, or Planned without an approved FTHA |
| Scheduled | Logged as Repeat, Abort or No-test | Ready |
| Ready or Scheduled | FTHA superseded by an unapproved revision | Planned |

### 6.3 FTHA revisions (SRS-HA-012)

- An FTHA is identified by `tha_number` (e.g. THA-004) plus `revision` (0, 1, 2…).
- Only one revision of an FTHA can be the **current** one (`is_current = true`).
- Editing an approved revision creates a new row with `revision + 1`, status Draft, `is_current = true`, and sets the old row to `is_current = false`. The old row is never modified otherwise.
- While the new revision is not approved, its test points go back to Planned (SRS-TP-006).

### 6.4 Risk matrix (SRS-HA-007) [ASSUMPTION]

Stored per program as a 5 × 5 table, so the owner can replace it with their own definitions. Default:

| Probability \ Severity | 1 Negligible | 2 Minor | 3 Major | 4 Hazardous | 5 Catastrophic |
|---|---|---|---|---|---|
| **A** Frequent | Medium | Medium | High | High | High |
| **B** Probable | Low | Medium | Medium | High | High |
| **C** Remote | Low | Low | Medium | Medium | High |
| **D** Extremely remote | Low | Low | Low | Medium | Medium |
| **E** Extremely improbable | Low | Low | Low | Low | Medium |

`risk_level(severity, probability, matrix) -> RiskLevel` is a pure function in `domain/risk.py`. The FTHA overall risk is the maximum of its hazards (SRS-HA-008).

## 7. Key mechanisms

### 7.1 Safety gate (SRS-SEQ-003, SRS-SEQ-009)

Implemented once in `services/coverage.py`. It is called when a card is added to a sequence, when the sequence PDF is generated, and before a result is logged for a point that lost its approval:

```python
def assert_cleared_for_flight(session, point_id) -> None:
    if approved_ftha(session, point_id) is None:
        raise SafetyGateError(why_not_approved(session, point_id))
```

`why_not_approved` returns a readable reason, e.g. "FTR-002-01 is covered by THA-004 rev 2, which is in Draft". The UI shows it as is.

Tests cover: no FTHA, FTHA in Draft, FTHA Submitted, FTHA Rejected, FTHA approved then revised, and approved (passes).

### 7.2 Hazard suggestion by metadata (SRS-HA-004, SRS-HL-003)

1. For each covered test point, `domain/envelope.py` tells whether it lies in each region: low speed (below 1.3 × the program's stall speed), high speed (above 0.9 × Vmo or Mmo) and high altitude (above 0.8 × maximum altitude). The answer is yes, no, or unknown when a value is missing.
2. Query the library for active hazards where the technique of a point matches (upper and lower case are the same), or the hazard is tagged "all techniques" and has no region, a matching region, or a region that is unknown for a point.
3. Rank results: technique match first, then region match, then general hazards.
4. Show the list with a "why suggested" column (e.g. "technique STALL", "region unknown").

The function is deterministic: the same points always give the same suggestions. It needs no AI and no network.

### 7.3 Copy on select (SRS-HA-005, SRS-HL-004)

When the FTE picks a library hazard, `hazards.add_from_library()` creates an `FthaHazard` row in the program database with all text fields copied, plus `library_hazard_id` and `library_version`. Later library edits never touch it. A small "library has a newer version" note may be shown in a later phase.

### 7.4 Automatic status updates

| Event | Automatic effect | SRS |
|---|---|---|
| First test point created for an FTR | FTR → Planned | SRS-FTR-005 |
| FTHA approved | Covered points Planned → Ready | SRS-TP-006 |
| FTHA revised | Covered points → Planned. After the new approval, a point still in an open sequence → Scheduled | SRS-TP-006 |
| Card added to a sequence | Its point → Scheduled | SRS-SEQ-002 |
| Point result logged | Good: point → Flown. Repeat, Abort, No-test: point → Ready | SRS-LOG-003 |
| Flight closed by the FTE | Good points → Cleared, or Ready when more good runs are required | SRS-LOG-003, -005 |
| All points of an FTR cleared | FTR → Satisfied | SRS-FTR-006 |

These run inside the same database transaction as the triggering change, so the data is never half-updated.

### 7.5 Three databases

- `session.py` opens three databases, each with its own migrations: `ftms.db`, `hazard_library.db` and `crew.db`.
- Only hazard suggestion and copy-on-select read the library, and only the crew lists of the flight forms read the crew database. Because data is **copied** across (library hazards into an FTHA, crew names into a flight), no foreign key ever crosses databases.
- Default file location: the user's application-data folder (`platformdirs`).

### 7.6 Import of requirements from PDF (SRS-FTR-009 to -014)

1. `documents/requirement_reader.py` reads the PDF with pdfplumber into plain data: the document ID and team from the cover, and for each requirement its title, its sections and the rows of its test conditions matrix.
2. `services/requirement_import.py` turns each requirement into the app's own fields and splits the matrix rows into proposed test points. This part knows nothing about PDFs.
3. The user checks the result, chooses the discipline and priority, optionally a technique for each test, and which lists of each row are split, and imports. The proposals are stored with the requirement as JSON.
4. `RequirementService.accept()` creates the points and clears the proposals in one transaction. `accept_document()` does this for every test under review.

**IDs.** The document gets a short name, proposed by `short_name()` from the document ID without its revision, year and number: `FTR-PERF-TP-TC-2026-001 (Rev B)` gives `FTR-PERF-TC`. The user can change it in the import window. Its tests are `FTR-PERF-TC-TP-001` and so on, and their points `FTR-PERF-TC-TP-001-01`.

**Document, test, point.** A document has no table of its own: each test is a row in `flight_test_requirement`, and the rows with the same `source_document` form the document (`group_by_document()`). Reviews, traceability and coverage work per test, so they are the same for imported and typed requirements. The document's status is calculated by `combined_status()`.

**The format.** The cover has a table with "Document ID" and "Originating Team", and a table with "FTR ID" and "Primary Regulation". Each requirement starts with a line `FTR-<TEAM>-<NNN> • …` followed by its title, and has numbered bold headings. Sections are found by a word in the heading:

| Heading contains | Becomes |
|---|---|
| Purpose, Objective | Objective |
| Regulation | Certification reference, when the cover table has none |
| Instrumentation, Equipment | Parameters to measure, together with the sampling rate |
| Conditions Matrix | Proposed test points; the first column is the condition ID |
| Procedure | Test procedure |
| Prerequisites | Prerequisites, together with the dependency on the cover |
| Pass / Fail | Success criteria |

**Splitting a row.** "10,000 & 25,000 ft", "MTOW & Light Wt", "Fwd & Aft Limit", "at 120, 180, 240 KIAS" and "VYSE, VYSE + 15 kt" each give one point per value. A sweep such as "6 speeds from 1.15 VS1 to VMO" stays one point, because one card covers it in one flight. Combinations of power or configuration also stay together, because the text does not say which belong together.

**Lists in a row.** `value_lists()` finds at most one list of each kind (altitude, speed, weight, CG) in a row:

- Altitudes: at the start of a part of a cell (parts are separated by `;`), such as `5,000, 15,000 & 28,000 ft` or `14,000 ft (VMO) & 26,000 ft (MMO)`. Under a heading without "altitude", only from 1,000 ft. A range such as `8,000–10,000 ft` and heights above ground stay text.
- Speeds, under a heading with "speed": numbers in KIAS or KCAS, or names such as `1.3 VS1, VA, 0.85 VMO` and `Trim at VH & LRC`.
- Weights and CG positions, under a heading with those words.

All lists are split at first. The user can untick one in the preview; its values then stay in the text only.

### 7.7 Shared columns of the test matrix (SRS-TP-012)

Each test of a document has its own condition headings, and new documents bring new ones. When the matrix shows more than one test, `condition_group()` in `services/conditions.py` chooses the column from the words in the heading. The first rule that fits decides:

| Column | Words in the heading | Examples |
|---|---|---|
| This point | "This point" | The value of a list that the point is for |
| Weight and CG | weight, CG, W/δ | Weight & CG, Gross Weight |
| Configuration | configuration, flap, gear, AFCS, autopilot, damper (not "Deceleration Configuration") | Flap / Gear, Configuration Change |
| Altitude and speed | altitude, speed points | Altitude & Speed Sweep, Power / Speed Points |
| Power and engines | power, engine, propeller, thrust, torque | Power Setting, Power & Trim Speed |
| Altitude and speed | speed, Mach, ambient | Target Speeds, Ambient & Entry Technique |
| Test type | test, type, objective, method, segment, mode, regime, maneuver, envelope point | Stall Type, Dynamic Mode, High-Speed Test |
| Other | Anything else | Sideslip Range |

The "speed" in "high-speed" does not count. A cell shows the text alone when it comes from one heading. It shows `heading: text` when several headings share the cell, and always in Other. A column without any text is left out. When the app has a column with the same name, the shared one is called, for example, "Configuration (requirement)".

## 8. Data model

### 8.1 Program database (`ftms.db`)

All tables also carry `created_at`, `created_by`, `updated_at`, `updated_by` (SRS-DATA-001), except `audit_log`, whose rows are written once and carry their own user and time.

Speeds are stored in KCAS or as a Mach number, in both unit systems. Altitude and weight are stored in metres and kilograms, and shown in ft and lb for imperial programs (SRS-DATA-004, SRS-PRG-005).

| Table | Key columns |
|---|---|
| `program` | id, name, description, objectives, unit_system, archived |
| `aircraft` | id, aircraft_type, registration (unique together), serial_number, max_weight_kg, fuel_capacity_kg, notes, active |
| `program_aircraft` | program_id, aircraft_id |
| `configuration` | id, program_id, name, description |
| `program_limits` | program_id, vmo_kcas, mmo, max_alt_m, min_weight_kg, max_weight_kg, cg_fwd_pct_mac, cg_aft_pct_mac, nz_min, nz_max, stall_speed_kcas |
| `risk_matrix_cell` | program_id, severity, probability, risk_level |
| `flight_test_requirement` | id, program_id, ftr_number, title, discipline, requester, objective, parameters, alt_min_m, alt_max_m, speed_min, speed_max, speed_type, weight_kg, cg_pct_mac, configuration_id, success_criteria, priority, cert_reference, procedure, prerequisites, source_document, source_ref, short_name, test_number, proposed_points (JSON, until accepted), status, return_reason. Shown as `FTR-<ftr_number>`, or `<short_name>-TP-<test_number>` when imported |
| `test_point` | id, program_id, number_prefix, tp_number, technique_code, title, alt_m, speed, speed_type, weight_kg, weight_label, cg_pct_mac, cg_label, configuration_id, condition_ref, test_conditions (the requirement's text, one `heading: value` per line), data_requirements, notes, runs_required, status. Shown as `<number_prefix>-<tp_number>`; the prefix is the ID of the point's first requirement, or the technique code for points from before this format |
| `test_point_counter` | program_id, number_prefix, last_number. Keeps numbers from being reused. The prefix `FTR` holds the highest number of a deleted typed requirement |
| `test_point_requirement` | test_point_id, requirement_id (many to many) |
| `test_point_prerequisite` | test_point_id, requires_test_point_id |
| `ftha` | id, program_id, tha_number, revision, is_current, title, raised_risk, status, author, approver, approved_at, rejection_reason. The overall risk is calculated from the hazards and `raised_risk`, and the techniques come from its points |
| `ftha_contributor` | ftha_id, name. Everyone who created, edited or submitted the revision, so they cannot approve it |
| `ftha_test_point` | ftha_id, test_point_id, snapshot_json (the point as it was when the FTHA was submitted) |
| `ftha_hazard` | id, ftha_id, description, causes, effects, mitigations, minimizing_procedures, emergency_procedures, severity, probability and risk both before and after mitigation, library_hazard_id, library_version |
| `test_card` | id, program_id, card_number, test_point_id (unique), tolerances, procedure_steps, data_to_record, limits, abort_criteria |
| `flight` | id, program_id, flight_number, planned_date, aircraft_id, configuration_id, pilot, copilot, fte, status, buildup_ack, buildup_ack_by, takeoff_weight_kg, fuel_kg, takeoff_utc, landing_utc, debrief_summary. `buildup_ack` holds the order and risks that were acknowledged, so a change asks again |
| `flight_test_card` | flight_id, test_card_id, sequence_order. These rows, in order, are the flight's test sequence |
| `test_point_log` | id, flight_id, test_card_id, on_condition_start_utc, on_condition_end_utc, result, pilot_comments, fte_comments, anomalies, snapshot_json (the card as it was flown) |
| `flight_log_entry` | id, flight_id, timestamp_utc, text |
| `audit_log` | id, table_name, record_id, field, old_value, new_value, user_name, user_role, timestamp_utc, comment |

### 8.2 Hazard library (`hazard_library.db`)

| Table | Key columns |
|---|---|
| `technique` | code, name, description (`STALL`, `ACCEL`, `CLIMB`, `TO`, `LDG`, `LEVEL`, `SYS`, `CAL`, `PROP`, `DIVE`). The starter list; a point or hazard can have any other technique as text |
| `hazard` | id, hl_number, version, description, causes, effects, mitigations, emergency_procedures, default_severity, default_probability, active |
| `hazard_tag` | hazard_id, tag_type (technique, flight_phase, envelope_region, aircraft_category, system), tag_value. The technique `ALL` marks a general hazard |
| `hazard_history` | hazard_id, version, snapshot_json, changed_by, changed_at |

The technique of a point or hazard is a code of the `technique` table or the user's own text, and may be blank for a point (SRS-TP-004). `find_technique()` turns a name or other spelling into the stored form. The lists offered in the forms are the table together with what points and hazards use.

### 8.3 Crew database (`crew.db`)

| Table | Key columns |
|---|---|
| `crew_member` | id, name (unique), callsign, function, affiliation, notes, active |

## 9. User interface

Main window with a navigation list on the left in four sections: Test program (Program, Overview), Planning (Requirements, Test points, Hazard analysis, Test cards), Flight (Sequence, Flight log, Reports) and Databases (Aircraft, Crew, Hazard library). The app starts on the Program screen. The window also has a header showing the active program, the open screen ("Program › Screen") and the "acting as" name and role (SRS-NFR-005).

The app uses Qt's Fusion style with a light theme on every system, set once in `ui/theme.py`. Each screen has one primary button in blue.

| Screen | Main content |
|---|---|
| Overview | Counts of requirements by status, a button for each workflow screen, latest status changes (SRS-PRG-006) |
| Program | Program details with aircraft and limits, configurations; load the sample program; back up |
| Requirements | Tree with status filter: document, its tests, their points (a typed requirement is one row); detail form; review of a test or a whole document; Accept / Return buttons; edit and delete while Submitted; import from PDF with a preview |
| Test points | Table + envelope plot side by side; "new from requirement" and grid generator; filter by status and requirement; details with edit, delete and prerequisites; test matrix with CSV export of the rows shown or the whole program |
| Hazard analysis | List of FTHAs; editor with suggested hazards panel, risk matrix of the program, Submit / Approve / Reject |
| Aircraft | Shared list of aircraft; add, edit, retire |
| Crew | Pilots and flight test engineers; add, edit, retire |
| Hazard library | Browse, edit, retire library hazards |
| Test cards | Table of cards; create a card from a test point; edit procedure, limits and abort criteria; badge when the FTHA is not approved |
| Sequence | Flights on the left; add test cards to a flight's sequence and order them; gate messages and warnings shown inline; export one PDF with all the cards |
| Flight log | Per-flight form; per-point results table; free-text entries; Close flight |
| Reports | Debrief summary and post-flight report export; traceability matrix with filters and CSV export |

Status is shown as a text badge with colour, never colour alone.

## 10. Documents

| Document | Module | Notes |
|---|---|---|
| Test sequence with its test cards | `documents/sequence_pdf.py` | One PDF, A5 portrait: summary page, then one page or more per card in sequence order; large type for conditions and limits |
| FTHA | `documents/ftha_pdf.py` | A4 landscape; hazard table, risk summary, approval block |
| Post-flight report | `documents/post_flight_report.py` | A4/Letter; summary counts, points table, anomalies, repeats, FTR changes, debrief |
| Traceability and test matrix CSV | `documents/csv_export.py` | UTF-8 |

Each document builder takes plain data objects from the services (not database rows), so it can be tested with sample data alone. The page size of the report (A4 or Letter) is chosen on the Reports screen. Each PDF states that it holds synthetic data and is not for real flight operations.

## 11. Error handling

- Rule violations raise domain errors (`InvalidTransitionError`, `SafetyGateError`, `ValidationError`). The UI shows their message in a dialog. They are expected and not logged as crashes.
- Unexpected errors are written to a log file in the application-data folder and shown with a short message.
- Each service call that changes data runs in one transaction; on error, nothing is saved.

## 12. Testing strategy

| Level | What | Tool |
|---|---|---|
| Domain | Status tables, risk matrix, unit conversion | pytest |
| Service | Every SRS requirement marked T, using a temporary in-memory database | pytest |
| Documents | PDFs are generated without error and contain the expected text | pytest + pypdf |
| UI | Main window opens; one end-to-end flow on the sample program | pytest-qt |

Test names include the SRS ID, e.g. `test_SRS_SEQ_003_gate_blocks_unapproved_tha`, so `tools/rtm.py` can write the RTM from the SRS and the tests. A test fails when `docs/RTM.md` is out of date or a requirement marked T has no test.

## 13. Build and release

- `uv` manages the environment; `pyproject.toml` pins dependencies.
- GitHub Actions runs Ruff, mypy and pytest on Windows and macOS on every push.
- On a version tag, GitHub Actions builds a Windows `.exe` and a macOS `.app` (zipped) with PyInstaller and attaches them to a GitHub Release.
- **[ASSUMPTION]** No code signing in Phase 1. Unsigned apps show a security warning on first launch; the README will explain how to open them.

## 14. Security and data

- No network access in Phase 1 (SRS-IF-003).
- No secrets stored. A future optional LLM feature will store its API key in the operating system's credential store (`keyring`), never in the database or repository.
- Only synthetic or public data in the repository (SRS-NFR-007).

## 15. Design decisions

| # | Decision | Alternatives considered | Reason |
|---|---|---|---|
| D-1 | PySide6 for the UI | Electron, Tauri, Tkinter, Flet | Python, native on both OSes, strong tables and plots |
| D-2 | Separate SQLite databases (program, hazard library, crew) | One database; server database | Library and crew are reusable across programs, and crew holds personal data; single-user app needs no server |
| D-3 | Copy library hazards into the FTHA | Link by ID | An approved FTHA must not change when the library changes |
| D-4 | Rules in the service layer, not the UI | Rules in forms | Testable, cannot be bypassed |
| D-5 | ReportLab for PDFs | HTML → PDF (WeasyPrint), Qt print | Precise kneeboard layout; fewer native dependencies to package |
| D-6 | FTHA revisions as new rows | Edit in place with history | Approved safety records stay untouched |
| D-7 | No in-app AI in Phase 1 | LLM features with API key | Offline, free, deterministic; AI appears as AI-assisted development and in later phases |
| D-8 | Test card is its own record; a sequence is an ordered list of cards | Cards generated on the fly from points on a flight | Matches how FTEs work; a card can be prepared early and reused when a point is repeated |
| D-9 | pdfplumber to read requirement PDFs | pypdf; an LLM | Reads table cells from their ruled lines, so text cannot slip into the wrong column. Offline and deterministic. pypdf joins neighbouring cells |

## 16. Phase 2 hooks

The design leaves room for Phase 2 without changes to Phase 1 tables:

- `test_point_log` already stores time on condition, so flight data can later be sliced per point.
- A new `flight_data` module will import CSV time histories linked to `flight.id`.
- Analysis results will link to `test_point_log.id`, closing the loop to the requirement.

## 17. Change history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-23 | First draft |
| 1.0 | 2026-12-23 | Approved. Test cards are their own records and come before the sequence; the sequence PDF includes all its cards (D-8) |
| 1.1 | 2026-12-24 | Approved. `audit_log` gains `user_role`, because SRS 2.2 stores the role with each action. Requirement weight and CG columns named with their units. Storage of speeds stated. Overview screen and light theme added. The condition columns of `flight_test_requirement` may be empty |
| 1.2 | 2026-12-24 | Approved. Test points: readable IDs with a counter, required runs, Flown → Ready/Planned, technique codes, Mach to KCAS conversion, and a separate migration folder for the hazard library |
| 1.3 | 2026-12-24 | Draft. Tables for hazard analysis, library hazards, cards, flights and logs brought in line with the code. Safety gate moved to `coverage.py`. Envelope regions defined. Closing a flight is the FTE's confirmation. Sample program, backup and RTM tool added. Left out for now: opening another program file, drag and drop in the sequence, and previews of PDFs. After the first review: aircraft and crew added, navigation in sections, limits shown with the program details, risk matrix moved to the Hazard analysis screen, app icon. Import of requirements from PDF and test matrix (7.6, 7.7, D-9). Own disciplines and techniques; `ftha.technique_code` removed |
