# Traceability matrix guide

The executable source of truth is the pair of machine-readable files:

- `docs/testing/requirements.csv` — 25 functional and 14 non-functional baseline requirements;
- `docs/testing/test_cases.csv` — mapped test case IDs, statuses, and pytest nodes when automated.

Run:

```powershell
python tools/trace_check.py docs/testing/requirements.csv docs/testing/test_cases.csv
```

The December 13, 2026 evidence reports 39/39 requirements mapped, 37 automated
mapped cases passing and two `NOT RUN` cases. The two requirements not yet
passing are keyboard usability (`REQ-NF-USAB-02`) and a standalone Windows
package (`REQ-NF-PORT-01`). The checker also verifies source design/code
references where supplied and fails structural trace errors. It does not claim
that `NOT RUN` manual work passed.
