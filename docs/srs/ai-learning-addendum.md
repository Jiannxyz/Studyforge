# StudyForge ML and AI requirements addendum

The team retained supervised risk and the four educational AI tasks from the concept paper. StudyForge uses SQLite in the application-data folder, with the existing MVVM, service and repository layers. This addendum records the implemented scope for reconciliation with the full course SRS.

- **ML-01** — Estimate one of three learning-risk categories from at least three recorded scores. Show the source and the model version. Keep the rules-based estimate available when evidence or a valid model is unavailable.
- **ML-02** — Evaluate three supervised candidates and a baseline on separated learner groups. Document dataset compatibility, class performance and limitations.
- **ML-03** — Combine the estimate with the current priority factors. Keep deadline, reservation, budget, state transition and durable undo behavior. Confirm the selected plan before saving.
- **LP-01** — Compute mastery from the mean of active assessment scores. With no scores, report Not Started until a completed study session exists, then Learning. With scores, report Weak below 60%, Developing from 60% to below 80%, and Mastered at 80% or higher. Retakes, corrections, deletion and Undo use the current evidence. A recorded zero is an assessed score. These thresholds are provisional product choices and remain distinct from the ML risk categories.
- **LP-02** — Recommend a study activity per ranked topic and preview allocation. Start new topics with concept review. Suggest retrieval practice for weak, high-risk or studied but unassessed topics. Recommend distributed review when other studied topics are due. A recently missed session can also prompt retrieval practice. Opening practice preselects the authorized topic. The learner separately consents and requests generation.
- **LP-03** — Count seven calendar days since the most recent active assessment or completed session as the provisional review interval. Project the elapsed interval to the chosen plan date using only known evidence as of today. Actual activity resets the interval. A missed session raises review priority without resetting the date. Deadlines and study budgets continue to affect ranking and scheduling. This is a planning heuristic with no validated learning-outcome claim.
- **AI-01** — Generate a bounded multiple-choice practice quiz for an owned topic. Score locally and save only at the learner’s explicit request through the existing assessment service. Mark the result as AI practice.
- **AI-02** — Generate a structured explanation with steps and examples for the selected topic and learner question.
- **AI-03** — Summarize the supplied notes with key concepts and suggested review points.
- **AI-04** — Give constructive, ungraded feedback on a submitted response to a selected practice question.
- **AI-05** — Require explicit transfer consent. Submit only the selected topic title and relevant user-supplied educational input. Keep API configuration local to the current installation.
- **AI-06** — Preserve the last validated response by account, topic and task. Display the original fetch time, model and cached status. Keep academic features and local ML usable offline.

```mermaid
flowchart LR
    Views["Flet views"] --> VM["Academic and AI ViewModels"]
    VM --> Services["Workspace services"]
    Services --> SQLite["Repositories and local SQLite"]
    Services --> ML["Bundled score model"]
    ML --> Planner["Rule-based priorities and scheduler"]
    Services --> Client["Async HTTP client"]
    Client --> Gemini["Gemini API"]
```

See the [model card](../ml/model-card.md), [integration and configuration](../architecture/ai-integration.md), and [AI and ML traceability](../testing/ai-learning-traceability.md).

See the [SQLite decision](../architecture/adr/0001-combined-layer-dependencies.md#database-decision)
for deployment and reconciliation with the original proposal.
