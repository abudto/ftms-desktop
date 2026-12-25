# Software Requirements Specification (SRS): Phase 1

**Project:** Flight Test Management System (FTMS), desktop app
**Owner:** Achmad Budi Utomo
**Version:** 1.3 (draft)
**Date:** 2026-12-25
**Status:** Version 1.2 approved by owner, 2026-12-24. Version 1.3 changes await the owner's review
**Parent document:** `PRD.md`

---

## 1. Introduction

### 1.1 Purpose
This document states **what the FTMS software shall do** in Phase 1, as numbered, testable requirements. Each requirement traces to the PRD and will be traced to a test in the Requirements Traceability Matrix (RTM).

### 1.2 Scope
Phase 1 covers the Flight Test Engineer workflows: program setup, flight test requirements, test points, flight test hazard analysis (FTHA), test cards, test sequence, test log and post-flight report.

### 1.3 Conventions
- **shall**: mandatory. **should**: desirable, not required for the Phase 1 demo.
- Verification methods: **T** = test (automated), **D** = demonstration, **I** = inspection, **A** = analysis.
- Items marked **[ASSUMPTION]** were proposed defaults, accepted with the approval of version 1.0. They can still be changed through the change history.

### 1.4 Definitions

| Term | Meaning |
|---|---|
| FTE | Flight Test Engineer |
| Flight test requirement (FTR) | A request from a discipline engineer for data to be collected in flight. Not to be confused with the software requirements in this document. |
| Test point | One set of flight conditions at which a test technique is performed |
| FTHA | Flight Test Hazard Analysis |
| Hazard library | Separate database of reusable, generic hazards tagged with metadata |
| Test card | The instructions for flying one test point |
| Test sequence | The ordered set of one or more test cards for one planned flight |
| Safety gate | The rule that a test card cannot be put into a test sequence without an approved FTHA covering its test point |
| RTM | Requirements Traceability Matrix |

---

## 2. Overall description

### 2.1 Product perspective
FTMS is a stand-alone, single-user desktop application. It stores data in three local SQLite databases (program database, hazard library and crew) and produces PDF documents. It needs no network connection.

### 2.2 User roles
One person uses the app and acts in these roles. Each record stores the name typed by the user for the role that performed the action.

| Role | Actions |
|---|---|
| Discipline engineer | Submits flight test requirements |
| FTE | Reviews requirements; plans points; writes FTHAs; writes test cards; builds sequences; logs flights; writes reports |
| Approver | Approves or rejects FTHAs |

**[ASSUMPTION]** Phase 1 has no login or access control. The user picks a name and role from a list ("acting as"), which is stored with each action.

### 2.3 Operating environment
- Windows 10/11 (x64), macOS 13 or later (Apple Silicon and Intel).
- Display of at least 1366 × 768.

---

## 3. Functional requirements

### 3.1 Program setup (PRG)

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-PRG-001 | The system shall allow the user to create a test program with: program name, one or more aircraft from the aircraft list (SRS-AC-001), description and objectives. | T | FR-PRG-01 |
| SRS-PRG-002 | The system shall allow the user to define one or more aircraft configurations per program (name, description, e.g. "Cruise, gear up, flaps 0"). A configuration shall not change while a test point that uses it is covered by a Submitted or Approved FTHA. | T | FR-PRG-01 |
| SRS-PRG-003 | The system shall allow the user to define program limits: Vmo (KCAS), Mmo, maximum altitude (ft), minimum and maximum weight (kg or lb), forward and aft CG limits (% MAC), minimum and maximum load factor (g), and optionally the stall speed (KCAS). | T | FR-PRG-01 |
| SRS-PRG-004 | The system shall allow the user to archive a program; archived programs shall be read-only. | T | FR-PRG-01 |
| SRS-PRG-005 | The system shall let the user choose the unit system per program (SI or imperial) and shall display values in that system. | T | FR-PRG-01 |
| SRS-PRG-006 | The system shall show an overview of the open program with: the number of flight test requirements in total and by status (an imported document counts as one), a way to open each workflow screen, and the latest status changes with user and time. | T | FR-PRG-02 |

### 3.2 Flight test requirements (FTR)

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-FTR-001 | The system shall allow a flight test requirement to be submitted with: title, discipline, requester name, objective, parameters to measure, success criteria and priority (High/Medium/Low). The test conditions (altitude range, speed range, weight, CG, configuration), certification reference, test procedure and prerequisites shall be optional; a blank condition shall be shown as "Not specified". The discipline shall be chosen from a list or typed; a typed discipline shall be offered in the list from then on. | T | FR-REQ-01 |
| SRS-FTR-002 | The system shall assign each flight test requirement an ID that is unique within its program and does not change: `FTR-<NNN>` for a typed requirement, and `<requirement ID>-TP-<NNN>` for a test of an imported document, e.g. FTR-PERF-TC-TP-001. The number is the test's number in the document. The ID of a deleted typed requirement shall not be used again; a deleted document can be imported again with the same IDs. | T | FR-REQ-01 |
| SRS-FTR-003 | The system shall enforce the status flow: Submitted → Under review → Accepted or Returned; Returned → Submitted (after edit); Accepted → Planned → Satisfied. No other transitions shall be allowed. | T | FR-REQ-02 |
| SRS-FTR-004 | The system shall require a reason of at least 10 characters when a requirement is returned. | T | FR-REQ-03 |
| SRS-FTR-005 | The system shall set a requirement to Planned automatically when its first test point is created. | T | FR-REQ-02 |
| SRS-FTR-006 | The system shall set a requirement to Satisfied automatically when it has at least one linked test point and all of them are Cleared. | T | FR-LOG-02 |
| SRS-FTR-007 | The system shall reject an attempt to create a test point from a requirement that is not Accepted or Planned. | T | FR-TP-01 |
| SRS-FTR-008 | The system shall warn the user when a requirement's test conditions fall outside the program limits. Conditions that are not specified shall not be checked. | T | FR-REQ-01 |
| SRS-FTR-009 | The system shall read flight test requirements from a PDF in the engineering team's format (SDD 7.6) and show the requirements and proposed test points it found before anything is saved. A file that cannot be read shall be refused with the reason. | T | FR-REQ-04 |
| SRS-FTR-010 | Each test of an imported document shall be stored as a flight test requirement with status Submitted, with its document ID and its ID in that document. The user shall give the document a short requirement ID, such as FTR-PERF-TC, which the system proposes from the document ID and which no other document in the program can have. The import shall store all chosen tests or none, and shall refuse a test that the program already has from the same document. | T | FR-REQ-04 |
| SRS-FTR-011 | The system shall find the altitudes, weights, CG positions and speeds listed in each row of the test conditions matrix, and propose one test point for every combination. Before the import, the user shall be able to choose for each row which lists are split; a list that is not split stays together in one point. The row's text shall be kept word for word. A value shall be filled in only where the document states it: an altitude above ground, a speed in KIAS or a speed such as "1.15 VS1" shall stay text. | T | FR-REQ-04 |
| SRS-FTR-012 | When an imported requirement is accepted, the system shall create its proposed test points in the same step. | T | FR-REQ-04 |
| SRS-FTR-013 | The system shall show an imported document as one requirement that contains its tests, and each test with its test points, or its proposed points before acceptance. Each test has its own ID and status. The document's status shall be Returned when one of its tests is Returned, and otherwise the status of its least advanced test. | T | FR-REQ-04 |
| SRS-FTR-014 | The system shall allow the review to be started for all Submitted tests of a document, and all its tests under review to be accepted, in one step for all of them or none. | T | FR-REQ-04 |
| SRS-FTR-015 | The system shall allow the content of a requirement or test to be edited while it is Submitted. Its ID, status and proposed test points shall not change. The audit log shall record who edited it, when, and which fields changed. | T | FR-REQ-05 |
| SRS-FTR-016 | The system shall allow a requirement or test to be deleted only while it is Submitted, and an imported document only while all its tests are Submitted, after the user confirms. The audit log shall keep the deleted ID, title, user and time. | T | FR-REQ-05 |

### 3.3 Test points (TP)

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-TP-001 | The system shall allow test points to be created from an accepted requirement, with the requirement's conditions pre-filled. Where the requirement gives a range, the system shall show the range and leave the value to the user. | T | FR-TP-01 |
| SRS-TP-002 | Each test point shall have: ID (the ID of its first requirement and a number, e.g. FTR-PERF-TC-TP-001-01 or FTR-001-01), title, data requirements, notes, number of good runs required (default 1) and status, and optionally: test technique, the requirement's condition ID and test conditions as text, altitude, speed (KCAS or Mach), weight, weight label (Light/Mid/Heavy), CG, CG label (Fwd/Mid/Aft) and configuration. Numbers shall count up per requirement and shall not be reused. Points created before this format keep their ID (e.g. STALL-01). The ID shall not change after the point is created. | T | FR-TP-01 |
| SRS-TP-003 | Each test point shall be linked to at least one flight test requirement; the system shall prevent saving a point with no link. | T | FR-TP-02 |
| SRS-TP-004 | The test technique shall be optional and in the user's own words. The system shall offer the techniques of the hazard library and those used before, and shall treat the same words in upper or lower case as one technique. | T | FR-HA-02 |
| SRS-TP-005 | The system shall enforce the status flow: Planned → Ready → Scheduled → Flown → Cleared. A Repeat, Abort or No-test result shall return the point to Ready. A Flown point that needs more good runs shall return to Ready, or to Planned if no Approved FTHA covers it. Removing its card from a sequence shall return the point from Scheduled to Ready. Ready or Scheduled shall return to Planned under SRS-TP-006. | T | FR-TP-01 |
| SRS-TP-006 | The system shall set a test point to Ready automatically when an FTHA covering it is Approved, and back to Planned if that FTHA is superseded by an unapproved revision. | T | FR-HA-06 |
| SRS-TP-007 | The system shall display test points on an altitude vs speed plot, coloured by status, with the program speed and altitude limits drawn. Speed shall be shown in KCAS; Mach shall be converted with the standard atmosphere. The number of points that cannot be shown shall be stated. | D | FR-TP-03 |
| SRS-TP-008 | The system shall warn when a test point lies outside the program limits. Conditions that are not specified shall not be checked. When altitude and speed are both given, the speed shall be checked against both Vmo and Mmo. | T | FR-TP-01 |
| SRS-TP-009 | The system should allow several test points to be generated at once from a grid (e.g. three altitudes × four speeds), with a preview before they are saved. | T | FR-TP-01 |
| SRS-TP-010 | The system shall allow a test point to be changed only while it is Planned and not covered by a Submitted FTHA, except its notes. | T | FR-TP-01 |
| SRS-TP-011 | The system shall allow a test point to be deleted only while it is Planned and has no dependent records. The deletion shall be written to the audit log. | T | FR-TP-01 |
| SRS-TP-012 | The system shall show a test matrix with one row per test point and its conditions side by side, for one test, one imported document or all requirements. For one test, each condition heading of the requirement has its own column. For several tests, the headings are grouped in the shared columns of SDD 7.7, without changing or leaving out any text. The matrix shown, and the matrix of the whole program, shall be exportable to CSV. | T | FR-TP-04 |
| SRS-TP-013 | The system shall open the Test points screen from a requirement, test or test point on the Requirements screen, showing its points. | T | FR-TP-04 |

### 3.4 Flight test hazard analysis (HA)

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-HA-001 | The system shall allow an FTHA to be created covering one or more test points. The FTE chooses which points belong together; the system shall say when their test techniques differ. A test point shall be covered by at most one current FTHA. | T | FR-HA-01 |
| SRS-HA-002 | Each FTHA shall have: ID (`THA-<NNN>`), revision number, title, the test techniques of its points, covered test points, list of hazards, overall risk level, status, author, approver, and approval date. | T | FR-HA-01 |
| SRS-HA-003 | Each hazard in an FTHA shall have: hazard description, cause(s), effect(s), mitigations, minimizing procedures, emergency/recovery procedures, and the severity, probability and calculated risk level both before and after mitigation. The risk after mitigation shall not be higher than before. | T | FR-HA-01 |
| SRS-HA-004 | When an FTHA is created, the system shall query the hazard library and list the library hazards whose metadata match the covered test points (see SRS-HL-003). It shall state how many of the points have no test technique, and which of their techniques have no hazard in the library, because hazards of a specific technique cannot be suggested for them. | T | FR-HA-02 |
| SRS-HA-005 | When the user selects a library hazard, the system shall copy it into the FTHA, storing the library hazard ID and library version it came from. | T | FR-HA-02 |
| SRS-HA-006 | The user shall be able to edit a copied hazard and add hazards that do not exist in the library. | T | FR-HA-01 |
| SRS-HA-007 | The system shall calculate each hazard's risk levels from its severity and probability using the program's risk matrix. A change of the matrix shall update Draft and Rejected FTHAs only. | T | FR-HA-03 |
| SRS-HA-008 | The system shall set the FTHA's overall risk level to the highest risk level after mitigation of its hazards. The FTE may raise it but not lower it. | T | FR-HA-03 |
| SRS-HA-009 | The system shall enforce the FTHA status flow: Draft → Submitted → Approved or Rejected; Rejected → Draft. A rejection shall require a reason of at least 10 characters. | T | FR-HA-04 |
| SRS-HA-010 | The system shall not allow an FTHA to be submitted with no test points, with no hazards, or with any hazard that has no mitigation or no risk rating. | T | FR-HA-04 |
| SRS-HA-011 | The system shall record the approver's name and the date and time of approval. The approver shall act in the Approver role, and the name shall differ from the name of everyone who created, edited or submitted that revision. | T | FR-HA-04 |
| SRS-HA-012 | The system shall make an Approved FTHA read-only. Editing it shall create a new revision in Draft status; the previous revision shall remain stored and viewable. | T | FR-HA-05 |
| SRS-HA-013 | The system shall show a disclaimer on the hazard suggestion screen: suggested hazards are a starting point, and the FTE and approver are responsible for completeness. | I | FR-HA-02 |
| SRS-HA-014 | The system shall allow the FTHA to be exported as a PDF. | D | FR-HA-01 |

**Risk matrix [ASSUMPTION]:** 5 × 5 matrix, configurable per program.

- Severity: 1 Negligible, 2 Minor, 3 Major, 4 Hazardous, 5 Catastrophic
- Probability: A Frequent, B Probable, C Remote, D Extremely remote, E Extremely improbable
- Default mapping to Low / Medium / High is defined in a table the user can edit (SDD section 6.4).

### 3.5 Hazard library (HL)

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-HL-001 | The system shall store the hazard library in a database separate from the program database. | I | FR-HA-02 |
| SRS-HL-002 | Each library hazard shall have: ID (`HL-<NNNN>`), version, hazard description, typical causes, typical effects, typical mitigations, typical emergency procedures, default severity, default probability, and metadata tags. | T | FR-HA-02 |
| SRS-HL-003 | Metadata tags shall include: test technique(s), from the list or in the user's own words, flight phase(s), envelope region(s), aircraft category(ies) and systems involved. A library hazard matches a test point when the point's test technique is among the hazard's techniques, or when the hazard is tagged "all techniques" and its envelope region matches the point or it has no region. Regions: low speed (below 1.3 × stall speed), high speed (above 0.9 × Vmo or Mmo), high altitude (above 0.8 × maximum altitude). When a region cannot be determined for a point, its hazards shall be suggested and marked "region unknown". | T | FR-HA-02 |
| SRS-HL-004 | Editing a library hazard shall increase its version number. Copies already in FTHAs shall not change. | T | FR-HA-05 |
| SRS-HL-005 | The system shall allow the user to add, edit and retire library hazards. Retired hazards shall not be suggested but shall stay stored. | T | FR-HA-02 |
| SRS-HL-006 | The system shall ship with a starter library covering at least: stall, level acceleration, climb/sawtooth climb, takeoff/landing performance, level flight performance, systems check, air data calibration, propeller drag and high-speed dive. | I | FR-DAT-01 |

### 3.6 Test cards (CARD)

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-CARD-001 | The system shall allow the user to create a test card from a test point, with the point's conditions, data requirements and linked FTR ID(s), and the test procedure of its requirement, pre-filled. A test point shall have at most one card, which is used again when the point is repeated. | T | FR-CARD-01 |
| SRS-CARD-002 | Each card shall have: card number (`TC-<NNN>`), program, test point ID, linked FTR ID(s), test technique, target conditions with tolerances, procedure steps, data to record, limits, abort criteria, FTHA ID, revision and risk level. | T | FR-CARD-01 |
| SRS-CARD-003 | Cards shall be sized for a kneeboard (half letter / A5 portrait), with one test point per card. | I | FR-CARD-01 |
| SRS-CARD-004 | Card text shall be readable printed in black and white; risk level shall be shown as text, not by colour alone. | I | NFR-04 |
| SRS-CARD-005 | The system shall allow a card to be drafted before its FTHA is approved, and shall show such a card as "FTHA not approved". **[ASSUMPTION]** | T | FR-HA-06 |

### 3.7 Test sequence (SEQ)

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-SEQ-001 | The system shall allow the user to create planned flights with: flight number, planned date, one of the program's aircraft, aircraft configuration and crew (pilot, co-pilot, FTE). Each planned flight shall have one test sequence. **[ASSUMPTION]** | T | FR-SEQ-01 |
| SRS-SEQ-002 | The system shall allow one or more test cards to be added to a test sequence and ordered within it. Adding a card shall set its test point to Scheduled. A card can be in a sequence only once, so each required good run is a flight of its own. | T | FR-SEQ-01 |
| SRS-SEQ-003 | **Safety gate:** the system shall refuse to add a test card to a sequence unless its test point is covered by an Approved FTHA, and shall tell the user which FTHA is missing or not approved. | T | FR-HA-06 |
| SRS-SEQ-004 | The system shall allow the user to define prerequisites between test points (point B requires point A to be Cleared). | T | FR-SEQ-02 |
| SRS-SEQ-005 | The system shall warn when a card is placed in a sequence and its point's prerequisite is neither Cleared nor placed earlier in the same sequence. | T | FR-SEQ-02 |
| SRS-SEQ-006 | The system shall warn when, within a sequence, a card with a higher FTHA risk level is ordered before a card with a lower risk level (build-up check). The user shall acknowledge the warning before the sequence PDF can be generated; the acknowledgement shall be recorded, and is needed again when the order or a risk level changes. | T | FR-SEQ-02 |
| SRS-SEQ-007 | The system shall warn when the FTHA covering a card in the sequence is High risk. | T | FR-SEQ-02 |
| SRS-SEQ-008 | The system shall generate one PDF per test sequence, containing a sequence summary page followed by every test card in the sequence, in sequence order. Each card page shall show the flight number and its position (e.g. "Card 2 of 5"). | T | FR-SEQ-03 |
| SRS-SEQ-009 | The system shall refuse to generate the sequence PDF if any card's test point is no longer covered by an Approved FTHA. | T | FR-HA-06 |
| SRS-SEQ-010 | The system shall refuse to generate the PDF of an empty sequence. | T | FR-SEQ-03 |

### 3.8 Test log (LOG)

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-LOG-001 | The system shall allow the user to record, per flight: crew, configuration, takeoff weight, fuel at takeoff, and takeoff and landing date and time (UTC). | T | FR-LOG-01 |
| SRS-LOG-002 | The system shall allow the user to record, per test card in the sequence: time on condition start and end (UTC), result (Good / Repeat / Abort / No-test), pilot comments, FTE comments, and anomalies. | T | FR-LOG-01 |
| SRS-LOG-003 | Recording a result shall update the point's status: Good → Flown, then after FTE confirmation Cleared, or Ready while more good runs are required (SRS-TP-005); Repeat, Abort or No-test → back to Ready, so its card can be put into a later sequence. | T | FR-LOG-02 |
| SRS-LOG-004 | The system shall allow free-text log entries with a timestamp, for events not tied to a test point. | T | FR-LOG-01 |
| SRS-LOG-005 | The system shall mark a flight as Closed when the FTE confirms the log. This requires takeoff and landing times and a result for every card. A closed log shall be read-only except for added notes and the debrief summary. | T | FR-LOG-01 |
| SRS-LOG-006 | The system shall check that time on condition lies between takeoff and landing times and warn otherwise. | T | FR-LOG-01 |

### 3.9 Post-flight report (RPT)

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-RPT-001 | The system shall generate a post-flight report PDF from a closed flight log. | D | FR-RPT-01 |
| SRS-RPT-002 | The report shall include: flight details, crew, configuration, summary counts (points planned, flown, good, repeat, aborted, no-test), a table of points and results, anomalies, points to repeat, requirements whose status changed, and an FTE debrief summary field. | I | FR-RPT-01 |
| SRS-RPT-003 | The FTE shall be able to write the debrief summary text before generating the report, also after the flight is closed. | T | FR-RPT-01 |

### 3.10 Traceability (TRC)

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-TRC-001 | The system shall display a traceability matrix with one row per test point: FTR ID, test point ID, FTHA ID/revision/risk, test card number, flight number, result and status. | D | FR-TRC-01 |
| SRS-TRC-002 | The traceability matrix shall be filterable by requirement, status and flight, and exportable to CSV. | T | FR-TRC-01 |

### 3.11 Sample data (DAT)

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-DAT-001 | The system shall include a sample program made only of synthetic data, which the user can load in one action. | D | FR-DAT-01 |
| SRS-DAT-002 | The sample program shall cover every Phase 1 workflow, including one FTHA in Draft so the safety gate can be demonstrated. | D | FR-DAT-01 |

### 3.12 Aircraft (AC)

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-AC-001 | The system shall allow the user to keep a list of aircraft, shared by all programs, with: registration, aircraft type, serial number, maximum takeoff weight, fuel capacity and notes. Registration and type are required and shall be unique together. | T | FR-AC-01 |
| SRS-AC-002 | A program shall have at least one aircraft and may have several. An aircraft shall not be removed from a program while a flight of that program uses it. | T | FR-AC-01 |
| SRS-AC-003 | The registration, type and serial number of an aircraft shall not change once a closed flight has used it. | T | FR-AC-01 |
| SRS-AC-004 | Aircraft shall not be deleted. The user shall be able to retire an aircraft, which is then not offered for programs that do not use it yet, and to restore it. | T | FR-AC-01 |

### 3.13 Crew (CREW)

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-CREW-001 | The system shall store the crew list in a database separate from the program database. | I | FR-CREW-01 |
| SRS-CREW-002 | Each crew member shall have: name (unique), callsign, function (Pilot or Flight test engineer), affiliation (Company, Authority or Military) and notes. Name and function are required. | T | FR-CREW-01 |
| SRS-CREW-003 | The pilot and co-pilot of a flight shall be picked from the pilots in the crew list, and the FTE from the flight test engineers, when the flight is planned and in the flight log. | T | FR-CREW-01 |
| SRS-CREW-004 | A flight shall store the names of its crew. A later change of the crew list shall not change a flight. | T | FR-CREW-01 |
| SRS-CREW-005 | Crew members shall not be deleted. The user shall be able to retire a crew member, who is then not offered for flights, and to restore them. | T | FR-CREW-01 |

---

## 4. Data requirements

| ID | Requirement | Verif. |
|---|---|---|
| SRS-DATA-001 | All records shall store created-by, created-at, updated-by and updated-at. | T |
| SRS-DATA-002 | Every status change shall be written to an audit log with: record, old status, new status, user name, timestamp and optional comment. | T |
| SRS-DATA-003 | Timestamps shall be stored in UTC and displayed in UTC, labelled "Z". | T |
| SRS-DATA-004 | Physical values shall be stored in SI units internally and converted for display, except speeds, which are stored as KCAS or Mach. | T |
| SRS-DATA-005 | The system shall never delete an FTHA, approval, flight log or audit record. Other records may be deleted only while they have no dependent records. | T |
| SRS-DATA-006 | The system shall allow the user to back up the program database to a single file. | D |

## 5. External interface requirements

| ID | Requirement | Verif. |
|---|---|---|
| SRS-IF-001 | Generated documents shall be PDF files saved to a folder the user chooses. | D |
| SRS-IF-002 | The traceability matrix shall export to CSV (UTF-8, comma separated). | T |
| SRS-IF-003 | Phase 1 shall make no network connections. | A |

## 6. Non-functional requirements

| ID | Requirement | Verif. | PRD |
|---|---|---|---|
| SRS-NFR-001 | The system shall run on Windows 10/11 and macOS 13 or later. | D | NFR-01 |
| SRS-NFR-002 | The system shall work fully offline. | D | NFR-02 |
| SRS-NFR-003 | The application shall start in under 5 seconds on a typical laptop. | T | — |
| SRS-NFR-004 | Generating a PDF for a flight of up to 20 test points shall take under 5 seconds. | T | — |
| SRS-NFR-005 | Each screen shall show the active program and the "acting as" name and role. | I | NFR-03 |
| SRS-NFR-006 | Automated tests shall cover every SRS requirement marked T, and the RTM shall show it. | I | — |
| SRS-NFR-007 | Only synthetic or public data shall be distributed with the application. | I | NFR-05 |
| SRS-NFR-008 | The application shall show its own icon in its windows and in the Dock or taskbar. | D | — |

## 7. Traceability

The RTM (`docs/RTM.md`, created during development) shall map each SRS requirement to its PRD requirement, design element (SDD) and test case.

## 8. Change history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-23 | First draft |
| 1.0 | 2026-12-23 | Approved. Sections 3.6 and 3.7 swapped: cards come before the sequence. SRS-CARD-001, -002 and -005 and SRS-SEQ-001 to -007 reworded; SRS-SEQ-008 to -010 added for the sequence PDF. SRS-TP-005 clarified |
| 1.1 | 2026-12-24 | Approved. SRS-FTR-001: test conditions are optional. SRS-FTR-008: only specified conditions are checked. SRS-PRG-006 added: program overview |
| 1.2 | 2026-12-24 | Approved. Test points: SRS-TP-001, -002, -005, -007, -008 and -009 reworded, SRS-TP-010 and -011 added. SRS-FTR-006, SRS-HL-006 and SRS-LOG-003 aligned |
| 1.3 | 2026-12-24 | Draft. Hazard analysis: SRS-PRG-002 and -003, SRS-TP-010, SRS-HA-001, -003 and -007 to -011, and SRS-HL-003 reworded. Cards to report: SRS-CARD-001, SRS-SEQ-002 and -006, SRS-LOG-001 and -005, SRS-RPT-003 and SRS-DATA-004 reworded. After the first review: sections 3.12 (aircraft) and 3.13 (crew) and SRS-NFR-008 added, SRS-PRG-001 and SRS-SEQ-001 reworded. Import from PDF: SRS-FTR-009 to -016, SRS-TP-012 and -013 added, SRS-PRG-006, SRS-FTR-001, -002, SRS-TP-002, SRS-CARD-001 and SRS-HL-006 reworded. Own disciplines and techniques, and a choice of splits: SRS-FTR-001 and -011, SRS-TP-002 and -004, SRS-HA-001, -002 and -004, and SRS-HL-003 reworded |
