# StudyForge integrated QA and Windows acceptance

December 11, 2026 · Windows x64 · Integrated application commit
`a1f25c122c47844eb8d92fbe73bed37c21d738bf`. The application and Windows archive
use that commit. The expanded tests and CI changes are on `feat/qa-release`.
Codex assisted with the QA tests, CI, packaging and evidence capture.

## Automated verification

| Python | Application baseline | QA branch suite | Combined line and branch coverage | Branch coverage | Services and ViewModels branch coverage |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3.12.13 | 331 passed | 339 passed | 84.46% | 68.27% (807/1,182) | 81.17% (362/446) |
| 3.14.5 | 331 passed | 339 passed | 84.03% | 68.27% (807/1,182) | 81.17% (362/446) |

Both expanded runs returned zero failures, errors and skips. [Pytest output](../evidence/pytest.txt)
and [service coverage](../evidence/coverage.txt) are from the Python 3.12 QA run.
The 84 uncovered service/ViewModel branch outcomes are listed by file and line
in the coverage report. Remaining paths include defensive error handling,
unsuccessful UI-driven commands, and less common planner and assistant states.
The new tests check dependency boundaries, source references in the existing
traceability notes, and preservation of a course draft across viewport changes.
The cache regression now checks that reopening a result preserves its fetch time.

Commands used in the matching virtual environments:

```powershell
python -m pip check
python -m ruff check --no-cache .
python -m ruff format --check --no-cache .
python -m pytest -q -p no:cacheprovider --cov-report=term --cov-report=xml:coverage.xml --cov-report=json:coverage.json --junitxml=pytest.xml
python -m coverage run --branch -m pytest -q -o addopts=--strict-markers -p no:cacheprovider
python -m coverage report -m --include="src/viewmodels/*,src/services/*"
actionlint .github/workflows/ci.yml
```

[GitHub Actions run 48752347583](https://github.com/Jiannxyz/Studyforge/actions/runs/48752347583)
passed both Windows jobs for `a1f25c1`. The updated workflow passed local
`actionlint` 1.7.7. Its hosted run is pending branch publication. It checks every
push and pull request, retains the Python 3.12 and 3.14 matrix, runs Ruff
formatting and uploads JUnit and branch-aware coverage XML. A separate job scans
the production source and both dependency lists. The assistant tests use mock
HTTP transport, so the workflow has no provider credential requirement.

## Application and integration acceptance

These checks used disposable SQLite data, fictional accounts and actual
application services. Automated desktop tests drove the production Flet control
handlers. The [human walkthrough](../architecture/production-frontend-handoff.md#desktop-acceptance)
lists the scenarios for the packaged app.

| Scope | Observed result |
| --- | --- |
| Startup and authentication | First-run provisioning, sign-in, deactivation, reactivation and password-reset regressions passed. |
| Academic records | Course/topic CRUD, assessment entry, retakes, corrections, and the distinction between an unassessed topic and a recorded zero passed. |
| ST1 shared state | Assessment and session writes refreshed loaded dashboard values. AI practice writes used the same notification path. |
| ST2 sessions | Session transitions, validations and missed history passed. Adviser submission and review used the saved plan snapshot. |
| ST3 undo | Deleted records could be restored after restart. Reversal of eligible session changes and stale-plan rejection passed. |
| ST4 preferences | Confirmed study budget and dark appearance persisted after the workspace reopened. |
| ST5 derived views | Mastery, risk, completed study and available minutes recomputed from stored records. |
| Offline ML | The bundled artifact passed hash validation. Insufficient history used fallback. Known inputs covered all three categories. In the native fixture, three scores displayed 58.0% mastery and the trained-model label. |
| AI task inputs and loading | Mock-provider quiz, explanation, summary and feedback were schema validated. Scoped inputs, consent, busy state, request timing and duplicate guarding passed. |
| AI failure and persistence | Mock offline, HTTP and malformed-response regressions preserved usable prior results. Reopened cache retained its original timestamp. Quiz scoring, explicit save and planner invalidation passed. |
| Adviser and Auditor | Assigned learner review and desktop audit integrity verification passed against the disposable installation. |

ST1–ST5 and API1–API6 labels above follow existing repository evidence and
[traceability notes](ai-learning-traceability.md). Formal reconciliation awaits
the original CCCS 106 brief and approved SRS/RTM. Jian recorded a separate live
Gemini smoke covering all four tasks in those traceability notes. Victoria's run
used mock transport. A live rerun in the final executable needs locally
configured provider credentials and a supported model.

## Native frontend acceptance

The real Flet desktop client produced 60 PNG frames for the first-run, sign-in,
Dashboard, Courses, Topics, Assessments, Study planner, Study sessions,
Settings, Undo, Accounts, Academic advising, Audit records, AI Study Assistant,
and About screens. Each was rendered at 360 and 1280 logical pixels in light and
dark modes. The harness verified the viewport size and selected route and
captured fictional populated learner, administrator, adviser and audit screens.
Keyboard traversal, assistive-technology behavior and the full set of packaged
dialogs remain open.

| ID | Affected area and reproduction | Expected | Observed evidence | Severity and owner |
| --- | --- | --- | --- | --- |
| QA-01 | Open the workspace at 1280 logical px and compare navigation with the desktop walkthrough. | The walkthrough describes how to navigate the current layout. | The walkthrough calls it a sidebar. The native `dashboard-1280-light.png` frame shows a horizontal navigation bar and menu. | Low · Christian, frontend handoff |

## Security regression and scanner evidence

Existing ordinary regression suites passed for password rules, generic
authentication failures, throttling, session expiration and revocation,
deactivation, service permissions, ownership and account isolation, separation of
duties and self-review denial, last-administrator protection, confidential data
encryption and AI cache, audit integrity, invalid installation keys, backup and
restore. These results are available to the human IAS reviewers.

- [Bandit 1.9.4 output](../../security/bandit_report.txt) records zero findings
  and zero skipped files in production source.
- [pip-audit 2.10.1 output](../../security/pip_audit.txt) records zero known
  vulnerabilities across 48 application and test pins and 17 ML training pins.

Victoria coordinates the official IAS controls and peer exchange with the human
team. That evidence, the approved access policy and the original CS 319 brief
remain open.

## Windows archive

- `StudyForge-1.0.0-windows-x64-a1f25c122c47.zip`, 65,564,069 bytes.
- SHA-256 `d8bfb6ba148ac2e85f6b9e1d05100cf2c906004af4198c5e60dc4aecd915ecc3`.
- Built on Windows with Python 3.12.13, Flet 0.86.5 and PyInstaller 6.22.3.
  The extracted, unsigned executable reports product version 1.0.0. Both SQL files,
  the risk model, four brand SVGs, three fonts and their licenses matched the
  source hashes. The ZIP passed CRC, path, checksum and local-data checks.
- The extracted package opened a native StudyForge window with a system-only
  PATH and provider configuration absent. It created a disposable SQLite
  database and separate local keys. The database passed integrity and
  foreign-key checks and included the AI cache table. The build inputs and ZIP
  contents passed a targeted check for provider-token and private-key markers.

Build from a fresh disposable checkout of the approved source. Keep packaging
tools in a build environment. On Windows, with that build environment active:

```powershell
$source = 'C:\path\to\clean-release-worktree'
$buildPython = 'C:\path\to\build-venv\Scripts\python.exe'
& $buildPython -m pip install -r (Join-Path $source 'requirements.txt') PyInstaller==6.22.3
& $buildPython -m pip check
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ./scripts/package-windows.ps1 `
  -SourceCommit a1f25c122c47844eb8d92fbe73bed37c21d738bf `
  -SourceDirectory $source -PythonExecutable $buildPython
```

Run these commands from the QA checkout with your local source and build
environment paths. The source checkout is disposable because the packer creates
its spec and intermediate build files there. The script writes the ZIP and
checksum to the QA checkout's ignored `dist/` directory. For independent
acceptance, verify the checksum before extracting the whole ZIP. Run
`StudyForge.exe` with its `_internal` directory in place. Complete the desktop
walkthrough with fictional data, offline inference, persistence and undo after
restart, and live provider checks under local configuration. Record the OS,
result, evidence and issues for each scenario.

## Human acceptance and release gates

The supplied SE1 specification requires UAT with at least three representative
users. Arrange consent and use anonymized participant IDs. Have participants
record an assessment/retake, build and complete a study plan, and reopen
preferences or recover an undoable action. Record the actual outcome and
verbatim or approved anonymized feedback. No participant session was completed
in this QA run.

Before packaging for submission, reconcile the approved SRS/RTM and original
CCCS 106 and CS 319 briefs. The supplied SE1 specification calls for its course
`check_layers.py` and `trace_check.py` outputs and the manuscript PDF. The
repository checks in this QA branch exercise import boundaries and source
references. The official tools and RTM CSVs are still needed. The CS 3110
specification's assignment header and body list different due dates (December
13 and December 10, 2026), and its team-size text differs from the project
roster. Confirm both with the instructor.

The combined guide calls for the same committed source ZIP in both classrooms
and the two tags on the same reviewed release commit. CS 3110 calls for its
separately named source ZIP, exported manuscript and supporting evidence. Once
the human team approves the reviewed release and all materials are committed,
the archive commands specified in the documents are:

```sh
git archive --format=zip --output combined_<teamname>_<project_name>.zip v1.0.0
git archive --format=zip --output CS3110_<TeamName>_FP.zip v1.0.0
```

Replace the placeholders before executing. Verify extracted source and required
evidence from the tagged revision. The standalone Windows ZIP is a separate
release asset. Independent package acceptance, UAT, formal IAS evidence,
course-source reconciliation, and review/hosted checks on the QA branch remain
release gates.
