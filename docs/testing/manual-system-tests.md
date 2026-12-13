# Pending manual system test sheet

Use fictional accounts and records only. Record executor, date, build commit,
device/OS, observed result, and supporting screenshot/video reference when the
human run occurs. Blank status means not executed; this file does not certify a
result.

| ID | Scenario | Expected result | Status | Evidence/reference |
| --- | --- | --- | --- | --- |
| MST-01 | At 360 px, sign in and view dashboard/course/planner navigation. | Controls remain reachable without overlap or clipped essential content. | NOT RUN | — |
| MST-02 | At 1280 px, create a fictional course/topic, record assessment and preview a plan. | State and calculated priority update; no raw DB action in view. | NOT RUN | — |
| MST-03 | Operate the representative student flow with keyboard only. | Focus order/visible focus/activation are usable; deviations logged. | NOT RUN | Maps to `REQ-NF-USAB-02` / TC-029 |
| MST-04 | On a Windows machine without Python, install/start the package and run a local smoke flow. | App starts and data folder/schema initialize without Python. | NOT RUN | Maps to `REQ-NF-PORT-01` / TC-035 |
| MST-05 | As adviser, review assigned learner submission and try own submission. | Assigned review works; self-review is refused. | NOT RUN | — |
| MST-06 | With optional assistant unavailable, request practice content. | Clear bounded error; course/planner data and prior cache remain usable. | NOT RUN | — |

Do not replace this sheet with fabricated checkmarks, signatures, participant
names, timing claims, or screenshots. Completed records belong to the human
team and should be reconciled with the trace matrix before release.
