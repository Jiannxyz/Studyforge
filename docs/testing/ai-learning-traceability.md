# ML and AI traceability

- **ML-01 / ML-03** — `ml/features.py`, `ml/predictor.py`, `services/planning_adapter.py` and `services/learning_engine.py`. Verify missing history, actual zeroes, known risk classes, fallback, displayed source, changed ranking after a saved assessment, and planner preview invalidation.
- **ML-02** — `scripts/train_risk_model.py` and `docs/ml/evaluation.json`. Verify disjoint learner sets, chronological feature windows, validation-based model selection, held-out metrics and portable estimator parity.
- **AI-01** — `services/ai_port.py`, `viewmodels/ai_assistant.py` and `viewmodels/assessments.py`. Verify answer validation, local scoring, explicit save with an AI-practice name, dashboard refresh and stale preview.
- **API1 / API3** — `views/ai_assistant.py` and `services/llm_client.py`. Verify an async request, visible loading, a time limit and the duplicate-request guard.
- **API2 / AI-02–AI-05** — `views/ai_assistant.py` and `services/ai_learning.py`. Verify task-specific parameters, bounded input, separate output structures and consent.
- **API4** — `services/llm_client.py` and `services/ai_learning.py`. Verify offline, timeout, configuration, provider HTTP errors, blocked content, malformed JSON and ambiguous MCQs.
- **API5 / AI-06** — `data/ai_repository.py` and `services/ai_learning.py`. Verify encrypted last-result replacement, offline retrieval after restart, failed-request preservation and isolation across accounts.
- **API6** — `services/llm_client.py` and the configuration guide. Verify key exclusion from URLs and saved data, timeout, cooldown, no automatic retry and safe errors.
- **ST1–ST5** — Existing shared-state, study-session, undo, preferences and derived dashboard suites. The practice-save scenario exercises the same assessment event as ordinary student results.

Use mock HTTP transport for repeatable verification. A live smoke test requires a configured provider account and supported model. It must use fictional educational content.
