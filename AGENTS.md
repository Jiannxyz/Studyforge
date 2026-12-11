# StudyForge - repository working instructions

## 1. Mission and authority

StudyForge is a higher-education adaptive study planner and the proposed combined CCCS 106 / CS 319 project, with the same application serving CS 3110. Deadline: December 10, 2026, 11:59 PM Philippine time. Target feature freeze December 6; target release December 9. These are targets, not proof of progress.

Read `StudyForge_Project_Playbook.md` and `IMPLEMENTATION_ROADMAP.md` if supplied in the workspace. The five original course PDFs, existing approved SRS and explicit instructor decisions govern. If an important source is missing, ask the human to provide it; do not invent requirements. Confirm the four-member roster, combined declaration and IAS track, organizational scenario, and any change to ML/LLM or database scope. Do not infer approval from these planning files. Do not restart or overwrite existing work. The roadmap starts from the first incomplete task; use actual repository evidence.

## 2. Team and file ownership

- **Jian Alvarez** (`feat/backend-finalization`) is the technical lead and owns backend, ML, AI integration and security implementation oversight. His paths include `src/services/`, `src/viewmodels/`, `src/data/`, `src/security/`, `src/ml/`, `src/assets/models/`, `scripts/train_risk_model.py`, `scripts/requirements-ml.txt`, and application composition in `src/main.py`, `src/workspace.py` and `src/desktop_lifecycle.py`. Jian owns service contracts and reviews approved AI assistance.
- **Christian Enzo Sta. Cruz** (`feat/frontend-redesign`) owns production Flet UI and UX in `src/views/` and visual assets under `src/assets/` outside `src/assets/models/`. His HTML design is the visual reference for the Flet implementation. Christian resumes ownership of the academic frontend and temporarily covers Arvin's planner, study sessions, account/admin/audit presentation, settings and About as needed. Christian owns presentation for the AI Study Assistant and coordinates interface changes with Jian.
- **Victoria Casey Alano** (`feat/qa-release`) owns ordinary application QA, `tests/`, `.github/workflows/`, Windows packaging and build tooling, release evidence and release coordination. She coordinates human IAS tests and peer exchange. The human team implements the official IAS verification and records the evidence.
- **Arvin Opiana** remains a team member. Preserve his existing work and attribution during Christian's temporary coverage. All four members review each other's PRs, contribute meaningfully and explain their own work. They update SE materials, author IAS documents and record actual evidence.

Jian and Christian agree on ViewModel and service contracts, navigation and lifecycle changes before either edits across the UI boundary. Jian and Victoria coordinate changes to `pyproject.toml` and `requirements.txt` so runtime pins, test configuration and packaging stay aligned. Victoria coordinates tests with the owner of the behavior under test. For a shared file, agree on one editor and the required reviewers before editing. Obtain the file owner's and lead's explicit approval before editing another owner's files. Preserve existing commits and attribute new work accurately. Jian's prior authorization for disclosed AI assistance on the temporary frontend work remains part of that work's attribution.

### Synchronizing the resumption baseline

Start from `1e76cb1b938fed89978ede88a75dff3a95a7c3c1`, the merge on GitHub `main` that includes the ML/AI candidate `6b93372`. Use a clean working tree. For a new clone, run `git clone https://github.com/Jiannxyz/Studyforge.git` and `cd Studyforge` first. In each clone, confirm that `origin` is the shared repository and that `origin/main` contains the baseline.

```sh
git status --short --branch
git remote get-url origin
git fetch --prune origin
git branch -r --contains 1e76cb1b938fed89978ede88a75dff3a95a7c3c1
```

After `origin/main` appears in the last command's output, run the command for your assignment. If the assigned branch exists locally, open it with `git switch <branch>`. If it exists on GitHub and you lack a local copy, use `git switch --track origin/<branch>` to pick up the shared work.

```sh
# Jian
git switch -c feat/backend-finalization 1e76cb1b938fed89978ede88a75dff3a95a7c3c1

# Christian
git switch -c feat/frontend-redesign 1e76cb1b938fed89978ede88a75dff3a95a7c3c1

# Victoria
git switch -c feat/qa-release 1e76cb1b938fed89978ede88a75dff3a95a7c3c1
```

Verify the new branch with `git status --short --branch` and `git rev-parse HEAD`. Publish branches only with separate explicit authorization. Use reviewed PRs for integration.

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
