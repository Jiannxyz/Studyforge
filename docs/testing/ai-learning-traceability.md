# ML and AI traceability

- **ML-01 / ML-03** — `ml/features.py`, `ml/predictor.py`, `services/planning_adapter.py` and `services/learning_engine.py`. Verify missing history, actual zeroes, known risk classes, fallback, displayed source, changed ranking after a saved assessment, and planner preview invalidation.
- **ML-02** — `scripts/train_risk_model.py` and `docs/ml/evaluation.json`. Verify disjoint learner sets, chronological feature windows, validation-based model selection, held-out metrics and portable estimator parity.
- **AI-01** — `services/ai_port.py`, `viewmodels/ai_assistant.py` and `viewmodels/assessments.py`. Verify answer validation, local scoring, explicit save with an AI-practice name, dashboard refresh and stale preview.
- **API1 / API3** — `views/ai_assistant.py` and `services/llm_client.py`. Verify an async request, visible loading, a time limit and the duplicate-request guard.
- **API2 / AI-02–AI-05** — `views/ai_assistant.py` and `services/ai_learning.py`. Verify task-specific parameters, exclusion of unrelated form fields, bounded input, separate output structures and consent.
- **API4** — `services/llm_client.py` and `services/ai_learning.py`. Verify offline, timeout, configuration, provider HTTP errors, blocked content, malformed JSON and Unicode, ambiguous quiz answers, and redacted transport tracebacks.
- **API5 / AI-06** — `data/ai_repository.py` and `services/ai_learning.py`. Verify encrypted last-result replacement, offline retrieval after restart, failed-request preservation and isolation across accounts.
- **API6** — `services/llm_client.py` and the configuration guide. Verify key exclusion from URLs and saved data, timeout, cooldown, no automatic retry and safe errors.
- **ST1–ST5** — Existing shared-state, study-session, undo, preferences and derived dashboard suites. The practice-save scenario exercises the same assessment event as ordinary student results.

## December 11, 2026 verification

| Workflow | Observed result |
| --- | --- |
| Offline training and inference | The bundled artifact and evaluation were reproduced from OULAD. All 14,449 held-out prediction vectors matched the reference implementation. |
| Live Gemini 3.5 Flash-Lite | A practice quiz, topic explanation, summary and answer feedback each passed the production schema validation using fictional inputs. Their original fetch timestamps were preserved in the cache. |
| Student practice and planning | Three saved scores produced 55% mastery and a model-backed 30-minute preview. Explicitly saving a 100% practice score refreshed dashboard mastery to 66.25% and invalidated the old preview. |
| Cache, authorization and recovery | Consent and topic scope blocked unauthorized generation. A signed-out service could no longer open saved responses. All four cached results were recovered after reopening the data and restoring a disposable backup, with provider configuration removed. |
| Failure path | Mock HTTP 429 left the previous successful result available. Regression tests cover malformed Unicode, task-specific field selection and sanitized transport errors. |

Use mock HTTP transport for repeatable failure and loading checks. The live smoke test used the production provider, services and ViewModels in a disposable data directory. Visible desktop and packaged Windows acceptance remain separate release checks.
