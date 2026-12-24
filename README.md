# FTMS: Flight Test Management System (desktop)

A desktop app that connects the documents of a flight test program, from the first requirement to the post-flight report.

> **Status:** early development. Every screen of the workflow works, from requirement to post-flight report. Use **Load sample program** on the Program screen to try it with synthetic data. Installers are not built yet.

## The workflow

```
Requirement → Test points → Hazard analysis → Test cards → Test sequence → Test log → Post-flight report
```

The goal is to enter information once and generate the rest from it.

**The safety gate:** a test card cannot be added to a test sequence until the hazard analysis for its test point is approved.

**Import from PDF:** the Requirements screen reads the engineering team's requirement PDF. One PDF is one requirement; inside it are its tests and their proposed test points. The format is described in the SDD, section 7.6.

## Documents

| Document | What it covers |
|---|---|
| [PRD](docs/PRD.md) | What the product does and for whom |
| [SRS](docs/SRS.md) | Numbered, testable requirements |
| [SDD](docs/SDD.md) | Architecture, data model and design decisions |
| [RTM](docs/RTM.md) | Which test checks which requirement |

## Run it

You need [uv](https://docs.astral.sh/uv/), which also installs the right Python version.

```bash
uv sync
uv run ftms
```

Run the tests with `uv run pytest`. After changing the SRS or test names, update the RTM with `uv run python tools/rtm.py`.

## How it is built

Python and PySide6 (Qt), for Windows and macOS. Development is AI-assisted with Claude Code: the requirements are written and approved first, and test names carry the ID of the requirement they check.

This is a personal portfolio project. It uses synthetic or public data only and is not approved for use on a real flight test program.

## Copyright

© 2026 Achmad Budi Utomo. All rights reserved. The code is shared for viewing only.
