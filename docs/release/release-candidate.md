# StudyForge 1.0.0 release candidate

The Windows candidate was built from `8073b842196605892583fd2f97489d23f2e9c11b` on `feat/frontend-integration`. The application is ready for team acceptance. Classroom submission depends on clean-machine verification, approved project scope, course evidence and release review.

## Native desktop acceptance

Production Flet controls and services ran against disposable SQLite installations. The harness captured 64 native Windows frames across 14 screens and two dialogs at 360 and 1280 logical pixels in both light and dark themes. The controls were driven programmatically. The [manual desktop walkthrough](../architecture/production-frontend-handoff.md#desktop-acceptance) remains the guide for human acceptance.

- **Academic workflow.** First-run setup created an administrator. The administrator created a Student through Accounts and assigned the Student to an Academic Adviser. The Student created a course and topic, recorded a 60% result and a 100% retake, generated and saved an explained 30-minute plan, and submitted it for review. Completing one session recorded 24 actual minutes. The Student also scheduled and marked a second session missed.
- **Persistence and undo.** The Student saved a 75-minute budget and dark theme, then deleted the retake. A separate desktop process reopened the same disposable storage and found the preferences and completed minutes. Undo restored the 100% result as attempt 2 and returned average mastery from 60% to 80%. Restoring the latest action in the same session also cleared the recent undo notice.
- **Role boundaries.** A second Student could not see the original Student's course. The assigned Academic Adviser accepted the submitted plan. The Auditor opened the audit viewer and verified audit integrity. Sign-out returned to the sign-in page.
- **Responsive layout.** Review covered the wide sidebar, compact navigation, Dashboard summary, all academic and account destinations, the topic form and a delete confirmation. Human keyboard, focus, overflow and error-state review on the final package remains. [360 px, light theme](../screenshots/dashboard-360-light.png) · [1280 px, dark theme](../screenshots/dashboard-1280-dark.png)

### Advanced State Management

- **ST1** — Dashboard changed after confirmed assessment and session actions through shared state.
- **ST2** — Planned, in progress, completed and missed appeared in the native workflow. Existing regressions cover invalid transitions.
- **ST3** — The deleted retake was recoverable after process restart. Existing regressions cover reversals of eligible session changes.
- **ST4** — Theme and study budget survived process restart.
- **ST5** — Assessment and session changes produced updated mastery and completed minutes from the stored records. Rankings and remaining availability are covered in the existing planning and dashboard tests.

## Engineering checks

- Python 3.12.10 and 3.14.7 each passed **302 pytest tests**. Overall statement-and-branch coverage was **85.66%** and **85.25%** respectively. Branch-only coverage was **70.27%** on both; branches in `src/services/` and `src/viewmodels/` reached **85.33%**. Combined statement-and-branch coverage in ViewModels and the data layer was **91.55%** and **91.45%**.
- A separate run of production security, hardening, authentication and lifecycle regressions passed **39 tests**. Existing tests exercised password and session behavior, four roles across eighteen service permissions, resource isolation, sensitive-action checks, encrypted fields, audit integrity and backup restoration.
- Ruff lint passed, Ruff formatting checked 89 files, `pip check` passed on both Python versions, and Git whitespace checks passed. A local AST check found zero disallowed direct imports in 20 files in `src/views/` and `src/viewmodels/`. The course LT5 layer checker and LT6 traceability checker and CSV inputs were unavailable, so their official checks remain open.
- GitHub Actions reported success on the latest `main` workflow at `e20994f`. The local release candidate has no remote CI result. [Python checks on main](https://github.com/Jiannxyz/Studyforge/actions/runs/47200740920)
- Bandit 1.9.4 scanned `src/` and `scripts/` with no findings or scan errors. pip-audit initially flagged pytest 9.0.2 for PYSEC-2026-1845. The approved update to 9.0.3 cleared the advisory across all 48 pinned requirements. A Git hygiene check found no suspicious tracked paths, matching credential patterns or suspicious paths in the outgoing commit history.
- These are local engineering checks. The team still needs the official IAS test records, peer results and instructor-required demonstration and disclosure. Local audit verification authenticates sealed history. Protect the original keys and separately retain trusted evidence if coordinated rollback must be detected.

## Standalone Windows build

The Windows x64 ZIP contains the executable, Flet runtime, and both production SQL assets. The SQL files match source. The ZIP passed CRC and file-path checks and includes Certifi's public CA bundle. The executable has Product Version 1.0.0 and is unsigned.

- Archive `StudyForge-1.0.0-windows.zip` — 64,815,153 bytes
- SHA-256 `95d74d07155a4ddde78dbe3db4ab98e07a9c2dadf11066e54cc5d0d609bb3203`
- The executable ran from the extracted ZIP with a disposable data directory and system-only PATH. It rendered first-run setup, initialized SQLite and passed SQLite integrity and foreign-key checks. On a subsequent launch it displayed sign-in and preserved the ID of a fictional account provisioned through the source account service. Package automation did not complete the first-run form. A human walkthrough on a separate Windows machine without Python remains required.
- Recovery is available through the [source CLI](../../README.md#backup-and-recover-local-data). This desktop archive contains the StudyForge desktop launcher. Windows distribution of the recovery commands can be evaluated separately.

To reproduce the desktop build from the repository root on Windows, use the pinned project dependencies and the same PyInstaller version. The build drops files into the ignored `dist/` directory.

```powershell
python -m pip install -r requirements.txt
python -m pip install PyInstaller==6.22.3
flet pack src/main.py --yes --onedir --name StudyForge --product-name StudyForge `
  --file-description 'StudyForge desktop study planner' --product-version 1.0.0 `
  --file-version 1.0.0.0 --distpath dist/windows-1.0.0 `
  --add-data src/data/schema.sql:data src/data/identity_schema.sql:data
```

Archive the entire `StudyForge/` folder, including `_internal/`, and calculate a SHA-256 checksum of the resulting ZIP. At acceptance, extract it outside the clone on a Windows machine without Python, run `StudyForge.exe`, and use fictional data and the manual checklist. Confirm the About version, first-run setup, all role entry points, saved records, preferences and undo after closing and reopening the package.

## Emerging technology scope

The CCCS 106 State Option covers advanced state management and does not require an external API. The concept paper also proposes a supervised risk classifier and LLM-assisted educational activities. The approved SRS or a written decision deferring those capabilities was unavailable. Current risk classification, prioritization and scheduling use deterministic rules.

If the approved SRS requires supervised ML, a separately evaluated offline classifier could use approved de-identified observations labeled by a later learning outcome. Acceptance would require held-out learners and future observations, a comparison with the rules baseline, and documented evaluation criteria. If LLM assistance remains required, the smallest separate candidate is practice-question generation from a generic topic using an approved local model. Acceptance would require validated output, a fallback for unavailable inference, and evidence that student records remain local. The team and instructor need to confirm the scope, model or dataset permissions, and release criteria before either feature is added.

## Submission checklist

### Shared CCCS 106 and CS 319 submission

- [ ] Confirm the approved team name, four-person roster, combined declaration, IAS track, organizational scenario and SDG.
- [ ] Complete one combined README with the required sections, demo setup and fictional seed instructions, issue reporting, license, credits, and link to the team-authored AI and contribution statement. The responsive screenshots are already linked in README.
- [ ] Team authors the eight IAS files, including the RBAC gate check, security design, threat and risk analysis, policy/compliance, business impact and recovery, test/peer evidence, development log, and contribution/disclosure. Include the approved diagrams, permission matrix, and actual Bandit and pip-audit reports under `security/`. Complete the required peer exchange and individual evaluations.
- [ ] Complete reviewed PRs, verify each member's real contributions and verify green CI on the reviewed final commit. Review the source ZIP exclusions and packaged files.
- [ ] Create annotated `v1.0.0` and `ias-final` on the same approved commit. Include the executable ZIP, SHA-256 checksums, system requirements, install steps and issue link on the GitHub Release page.
- [ ] Create `combined_<teamname>_<project_name>.zip` using `git archive` from `v1.0.0`. Use lowercase without spaces. Upload the identical ZIP and required repository, release and unlisted video links to both classroom tasks. Keep the exact submitted copy.
- [ ] Record the App Dev and IAS segments against the released code under their respective recording rules. Add the links in a README-only commit after tagging.

### CS 3110 submission

- [ ] Complete the approved final SRS, UML model suite, architecture diagrams, pattern cards, ADRs and requirements traceability matrix. Supply the LT5 and LT6 checker scripts and inputs.
- [ ] Gather actual test and branch coverage files, checker outputs, defect records and UAT from at least three representative users. Finish the release and rollback plan, estimates and risks.
- [ ] Export and commit `docs/CS3110_<TeamName>_Capstone_Manuscript.pdf` and the evidence before tagging. Include the course-required AI disclosure.
- [ ] Make `CS3110_<TeamName>_FP.zip` from the same release tag, then verify the extracted manuscript and evidence. Submit the GitHub and Release links, the unlisted 10–15 minute demo, and `CS3110_<TeamName>_Demo_Slides.pdf` if slides were used.
