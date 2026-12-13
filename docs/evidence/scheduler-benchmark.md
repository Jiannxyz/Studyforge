# Scheduler benchmark

Tested source commit: `655cd27673ac512d2ba45634c0e794a860818c02`.

On December 13, 2026, the local `plan_study()` function was measured in the package worktree on Windows with Python 3.14.7. The fixture supplied 200 `TopicInput` records with three synthetic scores each and a 120-minute budget. After 10 warm-up calls, 30 timed calls produced the following elapsed times:

| Measure | Result |
| --- | ---: |
| Minimum | 29.740 ms |
| Median | 34.739 ms |
| p95, inclusive quantile | 37.815 ms |
| Maximum | 40.374 ms |

This is a local synthetic diagnostic, not a concurrent-user or end-to-end desktop measurement. `REQ-NF-PERF-01` uses the measured condition and a 300 ms proposed acceptance target; the benchmark satisfies that target on this environment.
