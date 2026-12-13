# Scheduler benchmark

Tested application source `8d9d888a68a0a340cf16b8adfb590257d0a03374`.

On December 13, 2026, the local `plan_study()` function was measured on Windows x64 with Python 3.14.7. The fixture supplied 200 `TopicInput` records with three synthetic scores each and a 120-minute budget. After 10 warm-up calls, 30 timed calls in the standalone rerun produced these elapsed times.

| Measure | Result |
| --- | ---: |
| Minimum | 34.326 ms |
| Median | 42.232 ms |
| p95, inclusive quantile | 68.903 ms |
| Maximum | 95.662 ms |

The standalone rerun met the 300 ms diagnostic target. The same run performed alongside test and documentation jobs reached a 352.174 ms maximum and 233.059 ms p95. The result under contention remains outside the target. These figures measure local allocation only. Production desktop latency and concurrent-user performance have not been verified.
