# FTMS desktop: instructions for Claude Code

FTMS is a Python desktop app for flight test documentation, from requirement to post-flight report.

## Rules

1. **Never run `git commit`, `git push`, or anything that rewrites Git history.** Only Achmad commits and pushes, using Sourcetree. When work is ready, list the changed files and suggest a commit message.
2. **Read `docs/SRS.md` before changing behavior.** If a request conflicts with the SRS, say so and ask before writing code.
3. **New feature:** update the PRD and SRS first (and the SDD if the design changes), then write code and tests. If it is not part of the current feature, suggest a GitHub Issue instead.
4. **Use synthetic or public data only.** Never add real aircraft, employer, export-controlled or classified data.
5. **Keep the folder clean.** No scratch files, generated PDFs or databases in the repository.

## Architecture (details in `docs/SDD.md`)

- `src/ftms/domain/`: enums, status flows, risk matrix, errors. Pure Python.
- `src/ftms/data/`: SQLAlchemy models and sessions for the two SQLite databases.
- `src/ftms/services/`: all business rules, including the safety gate.
- `src/ftms/documents/`: PDF and CSV output.
- `src/ftms/ui/`: PySide6 screens.

Only `ui/` and `app.py` may import PySide6. The UI calls services and never touches the database. Business rules never go in the UI.

## Safety rules that must not be weakened

- A test card cannot join a sequence unless its test point has an approved FTHA (SRS-SEQ-003).
- An approved FTHA is never edited in place; a change creates a new revision (SRS-HA-012).
- An FTHA's author cannot approve it (SRS-HA-011).
- FTHAs, approvals, flight logs and audit records are never deleted (SRS-DATA-005).

## Commands

```bash
uv sync                # install everything
uv run ftms            # start the app
uv run pytest          # run the tests
uv run ruff check .    # lint
uv run ruff format .   # format
uv run mypy            # check types
```

All of them must pass before work is called done.

## Tests

- Test names include the SRS ID, for example `test_SRS_SEQ_003_gate_blocks_unapproved_ftha`.
- Every SRS requirement marked **T** needs an automated test.
