# Business impact and recovery

StudyForge desktop candidate `8d9d888`. AI-assisted analysis based on a disposable fictional installation. The following planning limits are proposals for the team. They are neither measured service levels nor institutional commitments.

## Critical functions

The maximum tolerable downtime (MTD) is the point when the interruption becomes unacceptable. RTO measures time from disruption to usable service. RPO limits the age of the last recoverable data.

| Priority and function | Consequence and temporary alternative | Proposed MTD | RTO | RPO |
| --- | --- | ---: | ---: | ---: |
| 1. Account access, authorization and audit verification | Every other protected function depends on trustworthy identity and history. Suspend access and document the interruption. | 4 h | 2 h | 1 h |
| 2. Academic records, scores and study history | Losing recent attempts changes the recommendations. Keep fictional pending corrections privately and reconcile after verification. | 8 h | 4 h | 1 h |
| 3. Planning and adviser decisions | An unavailable or stale plan can delay a review. Postpone the decision and keep the last confirmed schedule. | 24 h | 8 h | 1 h |

One snapshot covers all three functions. The shortest RPO determines the backup interval. Gemini availability is independent of local restore and does not block academic recovery.

## Proposed operating schedule

An authorized Administrator should create a new verified snapshot at least hourly while data changes, before installation changes and after important access changes. Record the time of the last successful copy. A missed copy threatens the one-hour RPO and should be reported promptly. The application does not run this schedule automatically.

Retain the two most recent verified copies and a protected daily copy for the exercise, subject to the team's retention decision. Store the archive outside the live installation under separate access control. Keep the matching keys in separately protected custody. The ZIP is authenticated, but compression leaves database contents readable to anyone with file access. Never place a working backup, keys, or live database in source control or the submission archive.

## Restore and validation

1. Stop conflicting use and preserve the original installation and evidence. Identify a known-good snapshot, its time, its source revision and the matching keys.
2. Follow the [backup and recovery commands](../README.md) using a **new** destination. The [recovery implementation](../src/security/recovery.py) verifies the archive and installation before publication. A failure stops recovery. Do not repair the evidence or overwrite the source.
3. Restore key access separately. Confirm fresh sign-in, continued denial of revoked access, matching sample records, preferences, foreign keys and Auditor verification. Review changes since the snapshot, especially old role assignments or account state. Resolve discrepancies before opening the recovered installation to users.
4. Measure elapsed time until service is usable and the age of the recovered snapshot at interruption. Compare both to the targets. Record actual lost work, any exceptions, the reviewer and a decision to resume or retain the outage.

## Evidence from the local exercise

[Captured values](evidence/ias-disposable-observations.json) from 13 December 2026, Windows x64, Python 3.14.7. The [regression transcript](evidence/ias-local-regressions.txt) also records the passing test `test_authenticated_backup_and_disposable_cli_restore`.

| Check | Source | Recovered |
| --- | --- | --- |
| Selected fictional courses | 1 | 1 |
| Selected fictional topics | 1 | 1 |
| SHA-256 of selected fields | `318e9e0bb580156b4d45812dcbd4948bd91bc01a2a455e49d0d47848889b1f66` | `318e9e0bb580156b4d45812dcbd4948bd91bc01a2a455e49d0d47848889b1f66` |
| SQLite integrity | Source fixture | ok |
| Foreign-key violations | Source fixture | 0 |
| Restored sessions and key file | Excluded from reuse | 0 sessions and no exported key file |

The recorded backup operation took 0.592 seconds and the restore operation took 0.212 seconds. These are isolated operation timings. The comparison covers the selected fields. Revoked sessions and a new restore event make whole-database identity inappropriate.

**Team exercise pending.** Record the operator, date, build, backup time, simulated interruption time, end-to-end recovery time, actual data loss, comparisons, Auditor evidence and exceptions. Leave the RTO and RPO verdict open until those measurements exist.
