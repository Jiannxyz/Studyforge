# Quality attribute scenarios and decisions

These scenarios turn the non-functional requirements in
`docs/srs/requirements.md` into verifiable engineering targets. “Verified”
means an automated check named in the trace matrix passed on this branch; it
does not substitute for usability observation, clean-machine packaging, or
institutional approval.

| Attribute | Stimulus and environment | Response/measure | Decision and evidence |
| --- | --- | --- | --- |
| Performance | A local user requests a preview for 200 synthetic topics with a 120-minute budget. | Pure scheduling finishes below the proposed 300 ms target on the measured Windows development machine. | Isolate the priority and allocation logic from UI/persistence. `docs/evidence/scheduler-benchmark.md` records 30 measured runs; `TC-026` passes. |
| Reliability | A plan persistence operation fails during its batch. | The repository transaction leaves no partial saved plan. | Repository transaction boundary and stale-preview receipt. `TC-032` passes. |
| Availability | The optional external assistant is unavailable or not configured. | Core academic/planning functions remain local; assistant error is bounded and presented without corrupting cache. | Offline SQLite and a separately configured Gemini client. `TC-027` and `TC-033` pass; no hosted availability SLA is claimed. |
| Security | An unauthorised actor or invalid session attempts a protected operation. | Service boundary denies it, audit/security behavior is tested, and no raw secret enters the logs. | Central account/security service and repository boundaries. Security regression cases `TC-036`–`TC-039` pass. |
| Maintainability | A prohibited cross-layer import is added. | Static checker reports the violation before release. | Layer map ADR and `tools/check_layers.py`; `TC-034` passes. |
| Usability | A user works at 360 px or 1280 px, or by keyboard. | Responsive visual checking is automated/recorded where available; keyboard verification still requires a human run. | `TC-028` passes. `TC-029` remains NOT RUN, so WCAG/keyboard conformance is not claimed. |
| Portability | A release is tested on a Windows machine with no Python installation. | Packaged application starts and completes a smoke scenario. | Required human/release evidence is pending; `TC-035` remains NOT RUN. |

## Architectural decision summary

| Decision | Rationale | Consequence |
| --- | --- | --- |
| Local Flet desktop client with SQLite | Offline academic work and minimal deployment infrastructure for the implemented MVP. | Installation-local accounts and data; no automatic sync or central tenant. |
| View → ViewModel → service → repository dependencies | Keeps UI and persistence from deciding policy and makes pure calculation testable. | More explicit contracts/composition, checked statically and behaviorally. |
| Pure ranking and scheduling engine | Repeatable explanations and deterministic unit testing. | Business rules must remain independent of Flet/SQLite/HTTP. |
| Bundled learning-risk artifact with fallback | Allows a versioned offline predictor when model input/artifact is valid. | The fallback is identified as such; it is not a claim of clinical or high-stakes prediction. |
| Optional Gemini adapter behind a protocol | Assistant features can time out/fail without blocking core study management. | Requires explicit runtime configuration and approved disclosure/privacy decisions. |

The concept paper proposed PostgreSQL/Supabase and optional ML/LLM scope. The
implemented SQLite/optional-integration direction is recorded as an engineering
fact, not evidence of instructor approval for any scope change.
