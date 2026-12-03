# StudyForge

StudyForge is a higher-education capstone for adaptive study planning. This initial scaffold displays the application name and development version.

## Run on Windows

From the repository root with Python 3.12 or newer installed:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python src/main.py
```

## Development checks

```powershell
.\.venv\Scripts\python -m ruff check .
.\.venv\Scripts\python -m pytest
```

The workflow runs these checks on Windows on every push and pull request. Pytest collects branch coverage from the application source.

## Layout

Flet screens belong in `src/views/`, screen state in `src/viewmodels/`, application logic in `src/services/`, and SQLite persistence in `src/data/`. The team owns `src/security/` and IAS materials. The top-level `security/` directory is for scan outputs. Place engineering work in the corresponding subfolders under `docs/`, support scripts in `scripts/`, and course tooling in `tools/`.

Use reviewed feature branches and Conventional Commits. Record AI assistance in the team's disclosure.
