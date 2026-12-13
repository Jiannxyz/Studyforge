# Test design and white-box basis

## Requirement-based partitions

| Area | Representative partitions and boundary conditions |
| --- | --- |
| Assessments | Unassessed versus recorded zero; score 0, 100 and invalid out-of-range; retake ordering and correction. |
| Planning | Zero/invalid/whole-minute budget; stable priority ordering; preview receipt stale versus current; batch persist succeeds or rolls back. |
| Session workflow | Planned → in progress → completed, missed → replacement, forbidden jumps, actual-minute requirements. |
| Access control | Active/inactive sessions, owner versus another learner, adviser relationship, self-review prohibition, audit sealing. |
| AI | Missing consent/configuration, provider timeout/HTTP failure, malformed structured result, cached prior result preservation. |
| Model | Insufficient history, valid bundled artifact, checksum/schema incompatibility, deterministic fallback identity. |

## White-box focus: `plan_study`

`src/services/scheduler.py::plan_study` is a pure function selected for
structural review because it implements the core allocation loop. Its current
control-flow basis is approximately V(G)=5: empty/nonpositive budget return,
ranked-topic construction, positive-total fallback, per-topic allocation, and
remainder distribution. Tests exercise empty input, zero and positive budgets,
ranked allocation, proportional amounts and deterministic totals. This is a
code-reading basis for targeted tests, not a claim that every path across the
whole application has formal basis-path coverage.

## Test case status convention

`PASS` in `test_cases.csv` is a mapped automated regression result. `NOT RUN`
means no qualifying execution evidence is available. The trace checker does
not convert a manual future activity into a passing test; it lists the linked
requirement as not yet passing.
