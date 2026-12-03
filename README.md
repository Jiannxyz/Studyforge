# StudyForge

StudyForge is a higher-education capstone for adaptive study planning.

## Run on Windows

From the repository root with Python 3.12 or newer installed:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python src/main.py
```

On a fresh installation, create the first administrator and then sign in. The production desktop shell opens Courses. Set `FLET_APP_STORAGE_DATA` to an absolute directory outside the repository to use disposable app data for a walkthrough.

## Local production data

The launcher uses `STUDYFORGE_AUDIT_KEY` and `STUDYFORGE_FIELD_KEY` when both are configured. Each must encode a distinct 32-byte key in base64. When both are absent on first run, StudyForge creates a key file in the application data directory, separate from SQLite. An existing database with missing or mismatched keys stops startup. Back up the database and its installation keys together in restricted storage.

Account display names are encrypted for new accounts. StudyForge hashes passwords with Argon2id and stores session token digests in SQLite. The audit log authenticates its entries and checks their order. A separate authenticated checkpoint seals the latest verified entry on startup and sign-out. This detects truncation through a sealed entry. Entries added after the last checkpoint and coordinated rollback of both files require separate, trusted evidence to detect.

## Development preview

Run the preview from the repository root after installing the dependencies:

```powershell
.\.venv\Scripts\python scripts/preview.py
```

The preview displays a fictional study session in a Flet window. Production builds use only the configured `src/` application directory. The target release is **1.0.0**. SQLite is provided by Python's standard-library `sqlite3` module.

## Development checks

```powershell
.\.venv\Scripts\python -m ruff check .
.\.venv\Scripts\python -m pytest
```

The workflow runs these checks on Windows on every push and pull request. Pytest collects branch coverage from the application source.

## Layout

Flet screens belong in `src/views/`, screen state in `src/viewmodels/`, application logic in `src/services/`, and SQLite persistence in `src/data/`. The team owns `src/security/` and IAS materials. The top-level `security/` directory is for scan outputs. Place engineering work in the corresponding subfolders under `docs/`, support scripts in `scripts/`, and course tooling in `tools/`.

Use reviewed feature branches and Conventional Commits. Record AI assistance in the team's disclosure.
