# Traceability matrix guide

The executable source of truth is the pair of machine-readable files:

- `docs/testing/requirements.csv` links 26 functional and 14 nonfunctional baseline requirements to their stakeholder need, design and code.
- `docs/testing/test_cases.csv` — mapped test case IDs, statuses, and pytest nodes when automated.

Run:

```powershell
python tools/trace_check.py docs/testing/requirements.csv docs/testing/test_cases.csv
```

The December 13, 2026 evidence reports 40/40 requirements mapped, 39 automated
mapped cases passing and two `NOT RUN` cases. The two requirements not yet
passing are keyboard usability (`REQ-NF-USAB-02`) and a standalone Windows
package (`REQ-NF-PORT-01`). The checker also verifies source design/code
references where supplied and fails structural trace errors. It does not claim
that `NOT RUN` manual work passed.

| Need | Stakeholder outcome |
| --- | --- |
| N-01 | Learners manage academic records and can see current progress. |
| N-02 | Learners decide what to study and retain their plans, history and preferences. |
| N-03 | Installation account holders and authorized staff access their own data and appropriate oversight, audit and recovery functions. |
| N-04 | Learners can request optional, consented AI learning assistance. |
| N-05 | Learners and maintainers need measurable usability, performance, reliable local storage and a portable Windows release. |


## Design links for the five core flows

| Use case | Requirements | Design | Representative checks |
| --- | --- | --- | --- |
| UC-01 Record an assessment | F-003 to F-007 | [Entry and validation](../srs/diagrams/activity-assessment.png) | TC-003 to TC-007 |
| UC-02 Plan and complete study | F-009 to F-015 | [Plan](../srs/diagrams/activity-plan-review.png), [session states](../srs/diagrams/study-session-state.png) | TC-009 to TC-015, TC-032 |
| UC-03 Practice quiz | F-019 to F-024, NF-IF-01 | [Local consent and Gemini](../srs/diagrams/sequence-ai.png) | TC-019 to TC-024, TC-030 |
| UC-04 Adviser review | F-016, NF-SEC-02 | [Assignment and decision](../srs/diagrams/activity-plan-review.png) | TC-016, TC-037 |
| UC-05 Change a profile picture | F-026, NF-SEC-03 | [Save and removal](../srs/diagrams/sequence-profile.png) | TC-041 |

The table omits the common `REQ-` prefix. Use the [full flows](../srs/use-cases.md)
and [class model](../srs/diagrams/domain-class.png) alongside the CSVs.

## How to interpret the measurements

TC-026 checks allocation behavior. Use the [standalone benchmark](../evidence/scheduler-benchmark.md)
for the 200-topic timing criterion, including the slower observation under contention.
For TC-027 check the 25-second outer deadline in [GeminiClient](../../src/services/llm_client.py)
alongside the simulated timeout response. TC-030 requires zero requests before
consent. Allowed request fields depend on the task and exclude account details.
TC-029 and TC-035 require observed execution on the relevant platform.

## Deferred scope

These four [scope decisions](../srs/requirements.md#deferred-and-explicitly-limited-scope)
are excluded from the 40 accepted implementation requirements and their pass statistics.

| ID | Scope | Disposition | Revisit when |
| --- | --- | --- | --- |
| DEF-01 | Hosted synchronization | Deferred | An approved multi-device architecture exists |
| DEF-02 | Institutional grading | Out of scope | A separate high-stakes assessment project is approved |
| DEF-03 | Deep knowledge tracing and reinforcement learning | Deferred | Suitable longitudinal data and validation are available |
| DEF-04 | Guaranteed online generation | Out of scope | A provider service commitment exists |
