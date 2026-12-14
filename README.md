Combined project: CCCS 106 + CS 319 (IAS Track A)

# StudyForge

**Windows prerelease 1.1.0-rc.2** uses the [team-hosted assistant](gateway/README.md). Extract the ZIP and run `StudyForge.exe`. On a new computer, open **AI Study Assistant** and send only the **Device ID** under **Task setup** to the team for approval. No API key is entered on the computer. The original academic release is preserved at [v1.0.0](https://github.com/Jiannxyz/Studyforge/releases/tag/v1.0.0).
### Recording a demonstration on Windows

Extract the complete ZIP, open the StudyForge folder and choose the launcher for your task.

| Launcher | What opens |
| --- | --- |
| `Start fresh demo.cmd` | A new blank installation with **Create the first administrator**. Use this once per take. |
| `Resume last demo.cmd` | The latest recording's accounts and records. Use this for the restart and persistence demonstration. |
| `StudyForge.exe` | The regular user database, including existing accounts after extraction or updates. |

Close StudyForge before switching. Each new take gets its own folder under `%LOCALAPPDATA%\StudyForge-Demos`. Previous takes stay on the computer. Use fictional data and keep these folders private. The normal setup and account rules still apply. The team AI device approval remains linked to the Windows profile.


**A Secure AI-Assisted Adaptive Learning and Study Optimization Platform for Higher Education**

StudyForge 1.0.0 is a local-first desktop capstone for an Academic Advising and Student Learning Support Unit in a higher education institution. Students often have to combine assessment history, deadlines and study time by hand. StudyForge brings those records together to recommend where to study next and lets assigned advisers review submitted plans. This scenario describes the intended academic prototype. Classroom declaration, instructor confirmation of Track A, the scenario and SDGs, and the four-member roster exception remain unverified.

**IAS One-Sentence Test.** Our system lets students manage their own academic records and personalized study plans, academic advisers monitor assigned students and review submitted plans, administrators manage accounts and access privileges, and auditors verify security events, while preventing unauthorized access, cross-account data exposure, privilege escalation and unauthorized self-review, with important actions recorded in an attributable audit trail.

**Sustainable development goals.** The team's primary goal is SDG 4, Quality Education, through personalized study plans, learning-risk estimates, progress analytics and educational AI assistance. SDG 16, Peace, Justice and Strong Institutions, is secondary and relates to controlled access, audit accountability and recovery. [UN Sustainable Development Goals](https://sdgs.un.org/goals)

## Features

- Courses, topics, assessments and retakes with search, progress summaries, recommendations and optional deadlines.
- Adaptive previews, explicitly saved schedules, four-state study sessions, durable undo and persistent preferences.
- Local supervised risk estimates from recent scores, with a rules-based fallback. The OULAD benchmark is module-level evidence. Local topic prediction remains unvalidated.
- First-run Administrator setup, password-confirmed account administration, optional Student self-registration, scoped adviser review, read-only audit and backup and recovery.

See the [risk model evaluation](docs/ml/model-card.md), [AI Assistant setup](docs/architecture/ai-integration.md), and [ML and AI Windows candidate report](docs/release/ml-ai-candidate.md). The earlier Windows candidate predates these features.

## Integration options

**Primary option — Advanced State Management.** ST1 shares confirmed changes across the workspace. ST2 enforces Planned, In Progress, Completed and Missed transitions. ST3 persists undo for supported academic changes. ST4 keeps the daily budget and appearance across restarts. ST5 derives dashboard counts, minutes and rankings from saved records.

**Additional option — REST API Integration.** API1 calls Gemini asynchronously. API2 sends consented task-specific fields. API3 provides loading and a timeout. API4 handles offline, timeout, rate-limit, HTTP and malformed-response failures. API5 preserves the last successful result and its timestamp for offline use. API6 uses server-held provider credentials in the prerelease and bounded requests. The assistant supports quizzes, explanations, summaries and answer feedback. [AI and ML traceability](docs/testing/ai-learning-traceability.md)

## Run from source

### Windows

From the repository root with Python 3.12 or newer installed:

```powershell
py -3 -m venv .venv
. .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
flet run src/main.py
```

### macOS or Linux

Use a desktop environment supported by Flet and a Python installation at version 3.12 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
[ -e .env ] || cp .env.example .env
flet run src/main.py
```

The source app defaults to team hosting when no developer key is set. [Direct Gemini access](docs/architecture/ai-integration.md#configure-gemini) is optional for source development. The Windows prerelease always uses the team service. Academic features and the local ML model work with Gemini unconfigured.

On a fresh installation, create the first administrator and then sign in. The workspace opens the first destination allowed for that account. Students and administrators start on Dashboard. Advisers and auditors have their own workspaces. Use Settings to apply the system, light, or dark theme when the account has access.

Student self-registration is off by default. An Administrator can enable it under **Accounts → Student registration policy** with password confirmation. Sign out to open **Create Student account**. When registration is disabled, contact the administrator for that installation. Separate computers have separate local SQLite accounts and settings. [Student onboarding](docs/architecture/account-onboarding.md)

## Fictional demo installation

Use a terminal with hidden password input and with `STUDYFORGE_AUDIT_KEY` and `STUDYFORGE_FIELD_KEY` unset. Activate the project environment and select a **new** directory outside Git. The seed script creates that directory under an existing parent. It prompts for four passwords, creates a locally keyed installation, and seeds academic records without calling Gemini. If setup stops after creating the directory, choose a new destination for the next attempt.

```powershell
$demoData = Join-Path $env:TEMP ("studyforge-demo-" + [guid]::NewGuid().ToString("N"))
$env:PYTHONPATH = (Join-Path (Get-Location) "src")
python scripts/seed_demo.py --data-dir $demoData
$env:FLET_APP_STORAGE_DATA = $demoData
flet run src/main.py
```

```bash
demo_root="$(mktemp -d)"
demo_data="$demo_root/records"
PYTHONPATH=src python scripts/seed_demo.py --data-dir "$demo_data"
FLET_APP_STORAGE_DATA="$demo_data" flet run src/main.py
```

| Role | Fictional username |
| --- | --- |
| Administrator | `demo-admin` |
| Student | `demo-student` |
| Academic Adviser | `demo-adviser` |
| Auditor | `demo-auditor` |

The supplied student has past scores for model inference, a completed session, study preferences, and a pending plan visible to the assigned adviser. Use the passwords chosen at the prompts. Reuse the same demo data directory when checking persistence. [Desktop walkthrough](docs/architecture/production-frontend-handoff.md#desktop-acceptance)

## Dashboard screenshots

The R7 Dashboard table shows the risk distribution and percentage of all active topics from stored assessment history. The Flet browser previews use fictional records and show compact navigation at 360 px and a persistent sidebar at 1280 px.

| Width | Light theme | Dark theme |
| --- | --- | --- |
| 360 px | [Dashboard table](docs/screenshots/finalization/dashboard-360-light.png) | [Dashboard table](docs/screenshots/finalization/dashboard-360-dark.png) |
| 1280 px | [Dashboard and study priorities](docs/screenshots/finalization/dashboard-1280-light.png) | [Dashboard and study priorities](docs/screenshots/finalization/dashboard-1280-dark.png) |

The account avatar opens shortcuts to Settings and About. The risk chips filter the priority queue, and the DataTable continues to show totals for all active topics. [Open profile menu](docs/screenshots/modern-profile-1280-dark.png)

The desktop layout puts plan allocations beside the plan settings and assistant responses beside task inputs. [Planner preview](docs/screenshots/premium-planner-1280-dark.png) · [AI Study Assistant](docs/screenshots/premium-ai-1280-light.png)

Earlier Flet browser interface for comparison. [360 px, dark theme](docs/screenshots/premium-dashboard-360-dark.png) · [1280 px, light theme](docs/screenshots/premium-dashboard-1280-light.png)

Native Windows evidence for the earlier candidate remains available. [360 px, light theme](docs/screenshots/dashboard-360-light.png) · [1280 px, dark theme](docs/screenshots/dashboard-1280-dark.png)

## Local production data

The launcher uses `STUDYFORGE_AUDIT_KEY` and `STUDYFORGE_FIELD_KEY` when both are configured. Each must encode a distinct 32-byte key in base64. When both are absent on first run, StudyForge creates a key file in the application data directory, separate from SQLite. An existing database with missing or mismatched keys stops startup. Keep an independent, access-restricted copy of the original installation keys for recovery.

StudyForge encrypts account display names with Fernet. Account screens receive a masked name and deliberate reveal requires administrator reauthentication. StudyForge hashes passwords with Argon2id and stores session token digests in SQLite. The audit log authenticates its entries and checks their order. A separate authenticated checkpoint seals the latest verified entry on startup and sign-out. This detects truncation through a sealed entry. Entries added after the last checkpoint and coordinated rollback of both files require separate, trusted evidence to detect.

The launcher records handled network, provider, and relevant storage failures in `studyforge.log` beside the SQLite database when the directory is writable. The log keeps the current file and two 256 KiB rotations. Entries use fixed messages and HTTP status codes. The database audit trail separately records authorized security events.

## Roles and permissions

Permissions are read from SQLite and checked in protected service calls. Students and administrators can operate on their own academic records. Advisers can read assigned learners and review their submissions. Auditors have read-only audit access.

| Permission codes | Student | Academic Adviser | Administrator | Auditor |
| --- | --- | --- | --- | --- |
| `course:read`, `course:write`, `topic:read`, `topic:write`, `assessment:read`, `assessment:write` | Own | | Own | |
| `session:read`, `session:write`, `preferences:read`, `preferences:write`, `dashboard:read`, `undo:read`, `undo:apply` | Own | | Own | |
| `advising:read`, `study_plan:review` | | Assigned learners, with self-review denied | | |
| `account:manage`, `role:assign` | | | Reauthentication for sensitive changes | |
| `audit:read` | | | | Read and verify |

The role model permits Student and Academic Adviser together. Administrator and Auditor are exclusive roles. The [access matrix](docs/security_design.md#permission-matrix) and [evidence register](docs/testing/requirements-closure.md#ias-team-deliverables) describe the implemented controls and open team checks.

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

The preview displays a fictional study session in a Flet window. Production builds use only the configured `src/` application directory. This branch builds **1.1.0-rc.2**. SQLite is provided by Python's standard-library `sqlite3` module.

## Development checks

```powershell
python -m ruff check .
python -m ruff format --check .
python -m pip check
python -m pytest
python tools/check_layers.py src
python tools/trace_check.py docs/testing/requirements.csv docs/testing/test_cases.csv
```

GitHub Actions runs `pip check`, Ruff lint and pytest on Windows on pushes and pull requests. Pytest collects branch coverage from the application source. Run the formatting, layer, and traceability checks locally as shown above.

For the dependency and source scans, install Bandit and pip-audit into a separate tools environment. Run the commands from the repository root using that environment. Victoria reviews findings and places the reviewed reports in `security/` for release.

```text
python -m bandit -r . -x "./tests,./.venv" -f txt -o security/bandit_report.txt
python -m pip_audit -r requirements.txt -o security/pip_audit.txt
```

## Architecture

```mermaid
flowchart LR
    Views[Flet views] --> VM[ViewModels]
    VM --> Service[Application services]
    Views --> Account[Account service port]
    Account --> Gate[Session and permission checks]
    Service --> Gate
    Gate --> Data[Repositories and SQLite]
    Service --> ML[Local ML predictor]
    Service --> Gemini[Async Gemini client]
```

The data layer uses parameterized SQL and foreign keys. The security boundary checks current permissions and record ownership before protected operations, and the SQLite audit trail uses an HMAC chain and checkpoint. See the [layer decisions](docs/architecture/adr/0001-combined-layer-dependencies.md), [backend contract](docs/architecture/backend-interface-contract.md), and [frontend handoff](docs/architecture/production-frontend-handoff.md).

## Build, install and report issues

The standalone Windows x64 candidate is built from `8d9d888` and checksummed. Independent acceptance on a machine without Python and publication of the final release are pending. [Provenance and acceptance checklist](docs/release/finalization-candidate.md) · [Prepared release commands](docs/release/final-release-commands.md) · [GitHub Releases](https://github.com/Jiannxyz/Studyforge/releases)

From the repository root in Windows PowerShell with the project environment active:

```powershell
python -m pip install PyInstaller==6.22.3
flet pack src/main.py --yes --onedir --name StudyForge --product-name StudyForge --icon src/assets/brand/studyforge.ico `
  --product-version 1.1.0-rc.2 --file-version 1.1.0.2 --distpath dist/release-1.1.0-rc.2 `
  --add-data src/data/identity_schema.sql:data src/data/schema.sql:data src/assets:assets
Copy-Item -Path scripts/windows/*.cmd -Destination dist/release-1.1.0-rc.2/StudyForge
```

Distribute the complete generated `StudyForge` directory. Recipients should compare the archive with the SHA-256 supplied with that build, extract it, and run `StudyForge.exe` with `_internal` beside it. The final Windows requirements and clean-machine results belong on the release page. Report defects with the app version, operating system and fictional reproduction steps. [GitHub Issues](https://github.com/Jiannxyz/Studyforge/issues)

## Team and review workflow

Jian Alvarez leads backend, integration, the learning engine and AI. Christian Enzo Sta. Cruz implemented the Flet redesign and Student onboarding UI. Arvin Opiana was assigned planner, settings and account presentation. Victoria Casey Alano owns QA, CI, packaging and release verification. [PR 14](https://github.com/Jiannxyz/Studyforge/pull/14) added dashboard and release-checksum coverage. The team still needs to reconcile individual contributions and review evidence in its disclosure. [Backend integration PR](https://github.com/Jiannxyz/Studyforge/pull/3) · [Frontend redesign PR](https://github.com/Jiannxyz/Studyforge/pull/4) · [Student onboarding PR](https://github.com/Jiannxyz/Studyforge/pull/5)

Jian temporarily covered frontend development, QA, CI, packaging and release preparation during teammate absences. Coordinate shared changes with the file owner and technical lead, and credit the people who performed the work. [Temporary responsibility record](https://github.com/Jiannxyz/Studyforge/commit/e30aeccb3244ad7bf683bc14d5534f92093f01e6)

Use scoped feature branches and Conventional Commits. Before merging, another team member must review the pull request. Check that the intended workflow passes, Ruff and pytest are green, and affected docs and evidence are current. Tag the verified release only after the package, submission documents and course evidence are ready.

## Credits, license and AI disclosure

StudyForge source is available under the [MIT License](LICENSE). Third-party assets and dependencies retain their respective terms. Flet is Apache-2.0, HTTPX is BSD-3-Clause, argon2-cffi is MIT, and cryptography is dual-licensed under Apache-2.0 or BSD-3-Clause. Development and measurement use pytest, pytest-cov and Ruff under MIT, and coverage.py under Apache-2.0. Other pinned dependencies retain their own upstream terms.

Inter, Montserrat, and Merriweather carry the SIL Open Font License 1.1. The [crest and wordmark](https://github.com/Jiannxyz/Studyforge/commit/cdb2da8) entered with the design system. The [planner illustration](https://github.com/Jiannxyz/Studyforge/commit/03dd18d) entered with the dashboard redesign. The original sources and reuse terms for those project images await team confirmation. Gemini is supplied by Google. The model uses the CC BY 4.0 Open University Learning Analytics Dataset by Kuzilek, Hlosta and Zdrahal. [Font notices](src/assets/fonts) · [OULAD attribution and model limits](docs/ml/model-card.md) · [Gemini API terms](https://ai.google.dev/gemini-api/terms)

Jian reports private instructor approval for disclosed AI assistance with production security and service implementation and verification. The reported scope covers identity and account provisioning, password handling, sign-in and sessions, authorization, ownership and separation of duties, audit integrity, encryption and key handling. The team used AI assistance for the PT09 diagnostic, integration and regression checks. [Approval scope recorded by the team](https://github.com/Jiannxyz/Studyforge/commit/6d2b1ce6e0db23384622a76fbbc599876af1004b) · [PT09 engineering disclosure](docs/architecture/production-frontend-handoff.md)

Under CS 319 §15.3 and the Combined Guide, the human team owns access policy decisions, official IAS verification, peer exchange, release evidence, IAS documents and recordings. Use fictional data and keep credentials, keys and personal records out of evidence. Codex also assisted with the eight draft IAS files, including proposed risks, policy and recovery targets. The [contribution and AI register](docs/contribution_and_ai_statement.md) identifies the work and limits of the evidence. The team must verify the scope of instructor permission, review or replace draft text, and supply personal records and official results before submission. Add the actual unlisted App Dev, IAS and CS 3110 recording links after tagging.

## Known limitations

Accounts, records and profile pictures belong to one SQLite installation. Model performance on OULAD informs an advisory feature. Offline AI use is limited to previously saved responses. Local key-file storage depends on access controls for the application data and keys. Independent Windows acceptance, course evidence and administrative approvals remain pending. [Current requirement status](docs/testing/requirements-closure.md)

## Software Engineering (CS 3110)

The candidate manuscript and engineering evidence describe application source `8d9d888`. The approved SRS and original laboratory reconciliation, actual M2 issues, effort comparison, representative UAT and the timestamped recording remain team deliverables. [Manuscript DOCX](docs/CS3110_AASA_Capstone_Manuscript.docx) · [Manuscript PDF](docs/CS3110_AASA_Capstone_Manuscript.pdf) · [Final checklist](docs/testing/cs3110-compliance-review.md) · [Engineering evidence](docs/evidence/) · [M2 issue filter](https://github.com/Jiannxyz/Studyforge/issues?q=is%3Aissue+label%3Aself-review)

```text
python -m coverage run --branch -m pytest -q --no-cov > docs/evidence/pytest.txt
python -m coverage report -m --include="src/viewmodels/*,src/services/*" > docs/evidence/coverage.txt
python tools/check_layers.py src > docs/evidence/check_layers.txt
python tools/trace_check.py docs/testing/requirements.csv docs/testing/test_cases.csv > docs/evidence/trace_check.txt
```
