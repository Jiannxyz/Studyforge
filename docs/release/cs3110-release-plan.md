# CS 3110 release plan

The intended application version is `1.0.0`. The manuscript package originated on `docs/cs3110-final-package` and was reconciled to application source `8d9d888` on `docs/final-academic-freeze`. Final tags remain pending. [Prepared release commands](final-release-commands.md)

## Release controls

1. Complete scoped changes on a feature branch and obtain a genuine teammate review before integration.
2. Run Ruff, pytest, branch coverage, the layer checker, the trace checker, and the project-management commands on the reviewed candidate.
3. Replace `NOT RUN` manual evidence only after the team performs the keyboard, representative UAT, and independent clean-machine checks using fictional data.
4. Reconcile the DOCX/PDF, evidence files, README, CHANGELOG, source revision, package checksum, and release tag to the same reviewed commit.
5. With explicit team authorization, create `v1.0.0` and `ias-final` on that same commit and publish the approved release assets. Do not move an existing tag.
6. Use `git archive` from the approved tag and inspect its extraction. Add recording links only in the required README-only post-tag commit.

## Branching, versioning, and rollback

StudyForge uses scoped feature branches and Conventional Commits. SemVer `1.0.0` is the intended first release. If a released build regresses, pause distribution, preserve the affected installation, restore from an authorized backup into a separate directory, validate audit integrity, and distribute only a separately reviewed corrective version. This plan does not authorize tag deletion, force-push, or replacing a published archive.

## CHANGELOG excerpt

The current `CHANGELOG.md` records the desktop workspace, academic CRUD, adaptive planning, local preferences and undo, account/adviser/audit features, local risk estimation, and optional AI learning assistance. It also records recent fixes for undo notices, bounded Gemini prompts, sanitized operational logging, and narrow-layout AI access.
