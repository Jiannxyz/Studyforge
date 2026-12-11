# StudyForge

StudyForge is a local-first higher-education capstone for adaptive study planning. It uses SQLite for local records and a trained model to estimate learning risk from recent assessment scores. The AI Study Assistant can generate practice quizzes, explanations, note summaries and answer feedback through Gemini.

See the [risk model evaluation](docs/ml/model-card.md), [AI Assistant setup](docs/architecture/ai-integration.md), and [ML and AI Windows candidate report](docs/release/ml-ai-candidate.md). The earlier Windows candidate predates these features.

## Run on Windows

From the repository root with Python 3.12 or newer installed:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python src/main.py
```

On a fresh installation, create the first administrator and then sign in. The workspace opens the first destination allowed for that account. Students and administrators start on Dashboard. Advisers and auditors have their own workspaces. Use Settings to apply the system, light, or dark theme when the account has access.

If you need an account, contact the StudyForge administrator for that installation. The Student self-registration backend is off by default, and the desktop registration and policy controls are pending frontend integration. Accounts and registration settings belong to the local SQLite installation. Separate computers have separate accounts. See the [Student onboarding and frontend contract](docs/architecture/account-onboarding.md).

For a walkthrough with fictional records, use a dedicated app-data directory and follow the [desktop acceptance checklist](docs/architecture/production-frontend-handoff.md#desktop-acceptance).

For the local Windows candidate, build and extract the ZIP, then open `StudyForge.exe` with its `_internal` directory beside it. The build commands, checksum, verification results and remaining submission items are in the [release candidate report](docs/release/release-candidate.md).

## Dashboard screenshots

These Windows captures use fictional records. The 360 px layout places navigation in a dropdown. The 1280 px layout shows the sidebar and study summary side by side.

[360 px, light theme](docs/screenshots/dashboard-360-light.png) · [1280 px, dark theme](docs/screenshots/dashboard-1280-dark.png)

## Local production data

The launcher uses `STUDYFORGE_AUDIT_KEY` and `STUDYFORGE_FIELD_KEY` when both are configured. Each must encode a distinct 32-byte key in base64. When both are absent on first run, StudyForge creates a key file in the application data directory, separate from SQLite. An existing database with missing or mismatched keys stops startup. Keep an independent, access-restricted copy of the original installation keys for recovery.

StudyForge encrypts account display names with Fernet. Account screens receive a masked name and deliberate reveal requires administrator reauthentication. StudyForge hashes passwords with Argon2id and stores session token digests in SQLite. The audit log authenticates its entries and checks their order. A separate authenticated checkpoint seals the latest verified entry on startup and sign-out. This detects truncation through a sealed entry. Entries added after the last checkpoint and coordinated rollback of both files require separate, trusted evidence to detect.

The launcher records operational failures in a bounded `studyforge.log` file in the app data directory when that directory is writable. Its messages use fixed text and omit user input, account details, and credentials.

## Backup and recover local data

Run these examples from the repository root in Git Bash with a disposable installation. Put the data directory and backup files outside the repository. Use an interactive terminal that supports hidden password input for backup and audit verification.

```bash
./.venv/Scripts/python.exe src/recovery_cli.py backup --data-dir "$STUDYFORGE_DATA" --output "$STUDYFORGE_BACKUP"
./.venv/Scripts/python.exe src/recovery_cli.py restore --archive "$STUDYFORGE_BACKUP" --target "$STUDYFORGE_RESTORED" --key-file "$STUDYFORGE_RECOVERY_KEY_FILE"
```

`STUDYFORGE_DATA` is the directory containing `studyforge.db`. `STUDYFORGE_BACKUP` names a new archive file and `STUDYFORGE_RESTORED` names a new directory. `STUDYFORGE_RECOVERY_KEY_FILE` points to the separately secured original key file. Omit `--key-file` to use both original key environment variables instead. Supply the same keys when starting the restored installation, using the environment or an authorized private copy of the key file in its data directory. Set `FLET_APP_STORAGE_DATA` to the absolute restored path and sign in again. Recovery invalidates saved sessions.

Backup asks for administrator credentials and writes a consistent SQLite snapshot with a signed manifest. Restore verifies the manifest, database integrity, foreign keys, encrypted names, and audit history before making a separate copy available. The archive contains academic and account data, including password hashes. Keep it in restricted storage. The archive preserves encrypted fields and uses ordinary ZIP compression. Installation keys are kept separately. Run `verify-audit` with an Auditor account. The automated recovery test compares identity rows, academic records, and preferences with the source, then signs into the restored database and verifies its audit chain.

```bash
./.venv/Scripts/python.exe src/recovery_cli.py verify-audit --data-dir "$STUDYFORGE_RESTORED"
```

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
