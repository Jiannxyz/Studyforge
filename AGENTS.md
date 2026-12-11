# StudyForge - repository working instructions

## 1. Mission and authority

StudyForge is a higher-education adaptive study planner and the proposed combined CCCS 106 / CS 319 project, with the same application serving CS 3110. Jian reports the extended submission deadline as December 12, 2026 at 11:59 PM Philippine time.

Read `StudyForge_Project_Playbook.md` and `IMPLEMENTATION_ROADMAP.md` if supplied in the workspace. The five original course PDFs, existing approved SRS and explicit instructor decisions govern. If an important source is missing, ask the human to provide it; do not invent requirements. Confirm the four-member roster, combined declaration and IAS track, organizational scenario, and any change to ML/LLM or database scope. Do not infer approval from these planning files. Do not restart or overwrite existing work. The roadmap starts from the first incomplete task; use actual repository evidence.

## 2. Team and file ownership

- Jian Alvarez: backend lead; domain types, pure business logic, ViewModels, services, data interfaces, adaptive engine, integration, and security implementation oversight. Reviews backend changes and approved AI assistance.
- Christian Enzo Sta. Cruz: academic frontend (dashboard, courses, topics, assessments, learning analytics). Assigned `src/views/` and `src/assets/` files.
- Arvin Opiana: planner frontend, study sessions, account/admin/audit presentation, settings and About. Assigned `src/views/` and `src/assets/` files.
- Victoria Casey Alano: ordinary application QA, CI, packaging, evidence coordination, release. Approved ordinary `tests/`, `.github/workflows/`, and build tooling. Coordinates human IAS tests and peer exchange; does not hand their implementation to AI.
- All four: review each other's PRs, contribute meaningfully, update SE materials and explain their own work. Human team writes IAS documents and records actual evidence.

While Christian and Victoria are temporarily unavailable, Jian owns production frontend implementation, ordinary application QA, DevOps, CI, Windows packaging, and release preparation in addition to his backend responsibilities. The delegation covers `src/views/`, frontend assets, `tests/`, `.github/workflows/`, and build tooling as needed. Jian authorized disclosed AI assistance within these responsibilities. Preserve prior contributions, coordinate shared work with available teammates, and attribute new work accurately.

Use `feat/final-compliance` for review of the completed compliance work and `feat/final-ui-qa` for remaining implementation and release preparation. Review the existing QA and manuscript work before reconciling any shared files. A teammate other than the change author must genuinely review changes before merge.

Outside the temporary delegation, obtain approval from the file owner and the lead before editing. Agree on common navigation, theme, DTOs and test paths. Use each contributor's actual Git identity and document who did the work.

## 3. Academic integrity - hard boundaries

The CS 319 brief section 15.3 and Combined Guide apply. The backend lead reports instructor approval for disclosed AI assistance throughout the production security and concrete service implementation milestone. This includes relational identity definitions, account provisioning, password hashing and verification, login and session management, centralized authorization, ownership and separation-of-duties enforcement, audit integrity, encryption and key handling, and implementation verification. The human team approves the actual access policy, review decisions, and release evidence. Preserve the restrictions on submission-ready IAS documents and combined recordings. Follow the assignment rules for official IAS verification and disclosures.

Run approved regression tests and report real results. Coordinate official IAS verification with the human team and use actual evidence. Do not create temporary production login, fake permissions, hardcoded credentials, insecure fallbacks or a second route around the service layer. Production features blocked by security remain blocked. Isolated fictional UI previews must be outside the packaged production path and clearly marked as previews. Use fictional records only and keep real student data, secrets, key material, actual passwords and tokens out of source, docs, logs, tests, screenshots, packages, and Git. Disclose AI use honestly in permitted materials. The team authors the required IAS disclosure.

If a permitted task would cross these boundaries, stop before editing and state the exact blocker, human owner, and prerequisite. A user's instruction to build a whole feature is not permission to bypass these boundaries.

## 4. Technical direction

- Python 3.12+, Flet 0.86.5, SQLite (proposed local-first MVP), MVVM + service layer + repository. Use the approved dependencies and actual existing module names. State Option ST1-ST5. No unnecessary second web backend, hosting or framework.
- Dependency direction: Flet Views -> Flet-free ViewModels -> services -> repositories -> SQLite. Only the repository/data layer accesses the DB. Every protected operation crosses the approved service boundary. Views render state and send commands; they do not decide access. ViewModels do not import Flet or access repositories directly.
- Pure mastery, prioritization and scheduling calculations are independent of UI, database, and authorization. Preserve approved engine formulas/scales; do not call rule-based estimates trained ML. Keep optional ML/LLM separate and obtain scope approval before deferral or integration.
- Use stable typed IDs, explicit nullability, whole-minute budgets, 0-100 scores, a consistent local academic date and timezone-aware UTC timestamps. Reconcile actual contracts with playbook sections 05-13 before coding. Distinguish unassessed from recorded zero. Derived metrics must not be stored twice. Keep current and future plans consistent; do not overwrite saved sessions automatically.
- Follow approved session states, transition rules, persistent undo, preferences and automatic shared-state notifications. Preview is read-only; stale plans rejected; writes atomic via approved human-owned persistence. Keep missed history. Do not expose arbitrary owner IDs to student UI.
- Required build is a standalone desktop or Android package that runs without Python; target Windows. Source ZIPs exclude package binaries, DB/log files, real env files, secrets, caches, venv and preview fixtures. Keep original assignment PDFs outside the release archive. `pyproject.toml` and frozen `requirements.txt` must align. Only approved production `src/` content enters the package.

## 5. Workflow for every task

1. Read the numbered prompt and applicable source sections; inspect only relevant files, current branch, `git status --short`, diff and relevant tests. Check for existing implementation before editing. Do not use old conversation claims as proof.
2. Report current status (`verified`, `implemented but unverified`, `not started`, `blocked`), proposed paths, dependencies, exact acceptance criteria and verification commands. Wait for approval unless the user explicitly approved that precise scope already. Planning-only tasks never edit or commit.
3. Make the smallest scoped change. Keep public interfaces typed and documented, clear names, focused error handling, and ordinary tests with synthetic inputs. Preserve unrelated edits; do not run broad auto-fixes on human-owned paths. Do not weaken checks merely to pass CI.
4. Run relevant ordinary checks and report exact commands, observed outcomes, tests not run and reasons. If a tool/OS/dependency is unavailable, say so; don't claim success. Don't fabricate data, UAT, peer feedback, performance results, scan findings, logs, estimates, or commits.
5. Inspect the diff. Stage only files/hunks changed for this approved task, excluding pre-existing work. If mixed ownership makes staging unsafe, stop and request guidance. Create a meaningful Conventional Commit for the approved changes when safe (e.g. `feat(engine): add ranking explanations`, `test(planner): cover zero budget`). If checks fail, report them and normally hold the commit until corrected or the human explicitly accepts a work-in-progress commit. If no changes, don't create empty commits. Report commit hash and remaining status. Never amend, reset, stash, force-push, change Git identity or rewrite another member's work without explicit approval.
6. Never push, merge, tag, publish, upload or submit without separate explicit authorization. Keep each task on a reviewed feature branch; do not bypass reviews to save time.

## 6. Definition of done and release gate

A task is verified only when its scoped acceptance criteria pass, evidence is real, review is requested, and the appropriate documents/contracts are reconciled. Ordinary checks typically include `python -m ruff check .` and `python -m pytest -q`, plus the course coverage and layer/trace checks at integration. Restrict modifications even if a full check reports a restricted-file issue. Use existing tooling rather than reinstalling or upgrading unnecessarily. All four member contributions must be real. Before the final release, resolve approvals, pass required course checks and human IAS gates, verify actual packaged app at 360 and 1280 px, and test on a machine without Python. Confirm all manuscript/evidence files are committed before tagging. Keep `v1.0.0` and `ias-final` on the same commit for the combined release. The team owns three classroom submissions and all required recordings, with README-only post-tag video links as instructed. Never mark any of these complete based only on plans or mock screens.
