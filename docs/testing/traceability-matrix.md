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
