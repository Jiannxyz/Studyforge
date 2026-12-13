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

`src/services/scheduler.py::plan_study` implements the core allocation. The
[control-flow graph](../srs/diagrams/scheduler-control-flow.png) treats the
budget guard as one decision and each comprehension as a single operation.
Four decision nodes give V(G) = 5 at that level. Python branch coverage also
reports control flow introduced by expressions and comprehensions.

| Path | Graph nodes | Existing automated witness in `tests/test_scheduler.py` |
| --- | --- | --- |
| P1 | A B C | `test_invalid_budget_even_with_empty_topic_list[-1]` rejects a negative budget. |
| P2 | A B D E F | `test_empty_and_single_topic_windows` returns an empty list for no topics. |
| P3 | A B D E G I J L | The single-topic case in `test_empty_and_single_topic_windows` assigns the whole budget without a remainder. |
| P4 | A B D E G I J K J L | `test_proportional_minutes_and_changed_inputs` exercises remainder assignment with positive priorities. |
| P5 | A B D E G H I J K J L | `test_tied_remainders_use_rank_order_even_when_all_priorities_zero[100]` exercises equal weighting and remainder assignment. |

## Test case status convention

`PASS` in `test_cases.csv` is a mapped automated regression result. `NOT RUN`
means no qualifying execution evidence is available. The trace checker does
not convert a manual future activity into a passing test; it lists the linked
requirement as not yet passing.
