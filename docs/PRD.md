# Product Requirements Document (PRD): Phase 1

**Project:** Flight Test Management System (FTMS), desktop app
**Owner:** Achmad Budi Utomo
**Version:** 1.3 (draft)
**Date:** 2026-12-25
**Status:** Version 1.2 approved by owner, 2026-12-24. Version 1.3 changes await the owner's review

---

## 1. Product summary

FTMS is a desktop app for the Flight Test Engineer (FTE). From one structured database, it manages the flight-test documentation chain and **generates the documents automatically**:

> Requirement → test points → hazard analysis (approval gate) → test cards → test sequence → flight → test log → post-flight report

Phase 1 covers the FTE side: before, during and after flight. Phase 2 (flight performance) is outside this document.

## 2. Users

| User | Role in the app |
|---|---|
| **Flight Test Engineer (FTE)**, primary | Reviews requirements, plans test points, writes the FTHA, writes test cards, builds test sequences, logs flights, writes post-flight reports |
| **Discipline engineer** (aero, performance, structures, propulsion, systems, or any other) | Submits flight test requirements |
| **Approver** (test director / safety review) | Approves hazard analyses |

In Phase 1 there is one person at the keyboard, who switches between these roles. Each record stores who did what, by name.

## 3. Phase 1 workflows

### W1. Test program setup
- Keep a shared list of aircraft (registration, type, serial, weights) and pick **one or more** for each program. A type certification program often flies two or more.
- Create a program: aircraft, configuration(s), program objectives.
- Enter limits: Vmo/Mmo, maximum altitude, weight and CG envelope, load factor limits.
- See an overview of the program: counts by status, a way into each workflow step, and the latest activity.

### W2. Flight test requirements
- A discipline engineer submits a requirement with: ID, title, discipline, requester, objective, parameters to measure, test conditions (altitude, speed, weight/CG, configuration; each one optional, because some tests, such as a systems check, do not depend on it), success criteria, priority, and certification reference (optional, e.g. a CS-25 or 14 CFR 25 paragraph).
- Status flow: **Submitted → Under FTE review → Accepted / Returned → Planned → Satisfied**.
- A returned requirement carries the FTE's reason.
- While a requirement is Submitted, before its review starts, it can be edited or deleted, for example to correct a typing mistake or a wrong import. After that, changes go through a return.
- Requirements can also be **imported from the engineering team's PDF**. One PDF is **one requirement** that holds several **tests**, and each test holds its **test points**: one for every condition to be flown. The app shows what it found, then stores the tests as Submitted with proposed test points. The FTE reviews the whole document at once or test by test. Accepting a test creates its points.

### W3. Test point matrix
- Test points are created from accepted requirements, one at a time or as a grid of altitudes and speeds. Each point links to one or more requirement IDs.
- Fields: point ID (from its requirement, e.g. FTR-PERF-TC-TP-001-01: requirement FTR-PERF-TC, test 001, point 01), title, test technique/maneuver (optional, in the user's own words), altitude, Mach/KCAS, weight, CG, configuration (conditions are optional), data requirements, number of good runs required, status.
- **Test matrix:** the points of a requirement with their conditions side by side, for planning and review. Tests with different condition headings share common columns, so they can be compared. The matrix of the whole program can be exported to CSV.
- Conditions can be changed only while a point is Planned, so an approved FTHA always covers the conditions that will be flown.
- Status flow: **Planned → Ready (FTHA approved) → Scheduled (its card is in a sequence) → Flown → Cleared**. A Repeat, Abort or No-test result returns the point to Ready so it can be scheduled again. So does a Good result while more good runs are required.
- Envelope plot: altitude vs speed, coloured by status.

### W4. Flight test hazard analysis (FTHA)
- Each FTHA covers a test or a group of test points.
- Each hazard has: description, cause, effect, mitigations, minimizing procedures, emergency/recovery procedures, severity, probability and the resulting risk level (from a risk matrix), before and after mitigation.
- Overall test risk: **Low / Medium / High**.
- Status flow: **Draft → Submitted → Approved / Rejected**. Approval records the approver's name and date.
- **Hazard suggestion by metadata (automation, no AI):** when an FTHA is created, the app proposes hazards from the **hazard library** that match the test points' metadata (see section 6). The FTE accepts, edits or rejects each one.
- **Safety gate:** a test card cannot be put into a test sequence until the FTHA covering its test point is approved.
- Submitting an FTHA locks the conditions of its points, so the approver sees what will be flown.
- Approved FTHAs are locked. A change creates a new revision.

### W5. Test cards
- Create a test card from a test point, with the point's conditions pre-filled. One test point per card.
- Each card has: conditions with tolerances, procedure steps, data to record, limits, abort criteria, and the FTHA reference and risk level.
- A card can be drafted before its FTHA is approved, but it cannot be put into a sequence until then.
- Kneeboard page format.

### W6. Test sequence
- A test sequence is the ordered set of **one or more test cards** for one planned flight (flight number, date, aircraft, crew). The crew is picked from the crew list before the flight.
- Order the cards in a build-up sequence (low to high risk and energy, inside to outside the envelope).
- Prerequisites: a point can depend on other points being cleared first.
- The app warns when the order breaks a prerequisite or goes against the risk build-up.
- **Sequence PDF:** one file with a sequence summary page followed by **all its test cards**, in sequence order.

### W7. Test log and post-flight report
- **Test log** per flight: crew, aircraft configuration, fuel/weight, takeoff and landing times. Per point: time on condition (start/end), result (Good / Repeat / Abort / No-test), pilot and FTE comments, and anomalies.
- Logging a point updates its status and the status of its requirement automatically.
- **Post-flight report / debrief summary** (PDF), generated from the log: flight summary, points flown and their results, anomalies, points to repeat, and requirements whose status changed.

## 4. Automation (the headline feature)

From one database, the following are produced or updated **without retyping**:

| Input | Automatic output |
|---|---|
| Accepted requirement | Suggested test points (conditions copied over) |
| Test point metadata | Suggested hazards from the hazard library |
| Test point | Test card, with conditions, FTHA reference and risk level pre-filled |
| FTHA approval | Test points become "Ready" and their cards can be sequenced |
| Test sequence | One PDF: sequence summary plus all its test cards |
| Test log entries | Point and requirement status updates, post-flight report (PDF) |
| Whole program | Traceability matrix (requirement → FTHA → point → flight → result) |

## 5. Functional requirements

| ID | Requirement |
|---|---|
| FR-PRG-01 | The user shall be able to create, edit and archive a test program with aircraft data and limits. |
| FR-PRG-02 | The system shall show an overview of the open program. |
| FR-REQ-01 | The user shall be able to submit a flight test requirement with the fields listed in W2. |
| FR-REQ-02 | The system shall enforce the requirement status flow in W2. |
| FR-REQ-03 | The system shall require a reason when a requirement is returned. |
| FR-REQ-04 | The user shall be able to import flight test requirements from the engineering team's PDF, with their test conditions as proposed test points, and see each PDF as one requirement with its tests and points. |
| FR-REQ-05 | The user shall be able to edit or delete a requirement before its review starts. |
| FR-TP-01 | The user shall be able to create test points from an accepted requirement, with its conditions pre-filled. |
| FR-TP-02 | Each test point shall link to at least one requirement. |
| FR-TP-03 | The system shall show the test points on an altitude–speed envelope plot, coloured by status. |
| FR-TP-04 | The system shall show and export a test matrix of the test points and their conditions. |
| FR-HA-01 | The user shall be able to create an FTHA for one test point or a group of points. |
| FR-HA-02 | The system shall suggest hazards from the hazard library that match the test points' metadata. |
| FR-HA-03 | The system shall calculate each hazard's risk level from severity and probability using a configurable risk matrix. |
| FR-HA-04 | The system shall record the approver's name and date when an FTHA is approved. |
| FR-HA-05 | The system shall lock an approved FTHA; changing it shall create a new revision. |
| FR-HA-06 | The system shall not allow a test card to be put into a test sequence unless its test point has an approved FTHA. |
| FR-CARD-01 | The user shall be able to create a test card from a test point, with the content listed in W5. |
| FR-SEQ-01 | The user shall be able to build a test sequence for a planned flight from one or more test cards, and order them. |
| FR-SEQ-02 | The system shall warn when a sequence breaks a prerequisite or the risk build-up. |
| FR-SEQ-03 | The system shall generate one PDF for a test sequence that includes all its test cards, in sequence order. |
| FR-LOG-01 | The user shall be able to record a test log per flight, with the fields listed in W7. |
| FR-LOG-02 | Logging a point's result shall update the point's status and its requirement's status. |
| FR-RPT-01 | The system shall generate a post-flight report PDF from the test log. |
| FR-TRC-01 | The system shall show a traceability matrix from requirement to result. |
| FR-AC-01 | The user shall be able to keep a list of aircraft, use one or more in a program, and pick one for each flight. |
| FR-CREW-01 | The user shall be able to keep a list of crew members and pick the pilot, co-pilot and FTE of a flight from it. |
| FR-DAT-01 | The system shall include a sample program made of synthetic data, for demos. |

## 6. Data architecture (proposed decision)

Three SQLite databases:

| Database | Contents | Why separate |
|---|---|---|
| `ftms.db`: **program database** | Programs, aircraft, requirements, test points, **FTHA instances** (the hazards as approved for this program), test cards, sequences, flights, test logs, reports | Everything that belongs to one program, kept together so the safety gate and traceability can be enforced with foreign keys |
| `hazard_library.db`: **hazard library** | Generic, reusable hazards with metadata tags: test technique/maneuver (e.g. stall, level acceleration, flutter, VMCA), flight phase, envelope region (low speed, high speed, high altitude), aircraft category, systems involved; plus standard causes, effects and mitigations | Reused across programs, grown over time, and can be shared or published separately |

How they connect:

1. When an FTHA is created, the app queries the library using the test points' metadata.
2. The FTE picks hazards, and each is **copied** into the program database, with a reference to its library ID and version.
3. The FTE then edits the copy for this program and submits it for approval.

The **crew database** `crew.db` holds pilots and flight test engineers. It is separate because crew members work on several programs, and it holds personal data. A flight stores the **names** of its crew, so an old flight log does not change when the crew list does.

**Why copy instead of link:** an approved FTHA must not change if the library is edited later. Each copy is a snapshot of what was approved and when.

## 7. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-01 | Runs on Windows 10/11 and macOS 13 or later. |
| NFR-02 | Works fully offline; no network or API key needed in Phase 1. |
| NFR-03 | Each record stores who created and changed it, and when (audit trail). |
| NFR-04 | Generated PDFs are readable when printed in black and white. |
| NFR-05 | Only synthetic or public data is included with the app. |

## 8. Proposed technology (to confirm in the SDD)

| Area | Choice |
|---|---|
| Language | Python 3.12+ |
| UI | PySide6 (Qt) |
| Plots | pyqtgraph or matplotlib |
| Database | SQLite, accessed through SQLAlchemy |
| PDF generation | ReportLab, or HTML templates rendered to PDF |
| Packaging | PyInstaller or Briefcase; Windows and macOS builds made on GitHub Actions |
| Development | Claude Code in VS Code |

## 9. Phase 1 demo (target 2026-12-31)

A video of about 60 seconds:

1. A performance engineer submits a requirement (e.g. level acceleration Ps survey).
2. The FTE accepts it, and test points are generated.
3. An FTHA is created, the hazard library suggests hazards, and the FTHA is approved. A card whose point has no approved FTHA is **blocked** from the sequence.
4. Test cards are created from the points and sequenced into Flight 1, and one PDF is generated with the sequence and all its cards.
5. The flight is logged, and the post-flight report is generated.
6. The requirement turns to **Satisfied** in the traceability matrix.

**If time runs short:** post on Dec 31 with steps 1–4 working, and add steps 5–6 in early January.

## 10. Future (not Phase 1)

- Phase 2: flight data import, synthetic data generator, data reduction, performance analysis (Ps from level acceleration first), results vs predictions.
- Machine learning on flight data (e.g. anomaly detection), running locally.
- Optional LLM features with an API key: requirement review, hazard brainstorm, report drafting.

## 11. Decisions on earlier open questions

Accepted with the approval of these documents on 2026-12-23.

| # | Question | Decision |
|---|---|---|
| Q1 | Risk matrix | 5 × 5, editable per program (SRS 3.4, SDD 6.4) |
| Q2 | First test techniques in the hazard library | Stall, level acceleration, climb/sawtooth climb, takeoff/landing performance |
| Q3 | Test card layout | One test point per card; a sequence holds one or more cards |
| Q4 | Requirements as PDF from the engineering team | Read by the app in the format of the owner's example of 2026-12-25: one PDF is one requirement; its tests have sections with fixed headings and a test conditions matrix (SRS-FTR-009 to -014, SDD 7.6). A test point is one flown condition. Points are created when the FTE accepts the test |

## 12. Change history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-22 | First draft |
| 1.0 | 2026-12-23 | Approved. Test cards now come before the test sequence; a sequence holds one or more cards, and its PDF includes them |
| 1.1 | 2026-12-24 | Approved. Test conditions of a requirement are optional (W2). Program overview added (W1, FR-PRG-02) |
| 1.2 | 2026-12-24 | Approved. W3: readable point IDs, optional conditions, required runs, and conditions locked once a point is Ready |
| 1.3 | 2026-12-24 | Draft. W4: risk before and after mitigation, and conditions locked on submission. After the first review: aircraft list with several aircraft per program, crew database (FR-AC-01, FR-CREW-01). Import of requirements from PDF and the test matrix (FR-REQ-04, FR-TP-04, Q4). Requirements can be edited and deleted while Submitted (FR-REQ-05). Disciplines and techniques in the user's own words, and a choice of how imported conditions are split into points |
