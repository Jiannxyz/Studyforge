# StudyForge ML and AI requirements addendum

The team retained supervised risk and the four educational AI tasks from the concept paper. StudyForge uses SQLite in the application-data folder, with the existing MVVM, service and repository layers. This addendum records the implemented scope for reconciliation with the full course SRS.

- **ML-01** — Estimate one of three learning-risk categories from at least three recorded scores. Show the source and the model version. Keep the rules-based estimate available when evidence or a valid model is unavailable.
- **ML-02** — Evaluate three supervised candidates and a baseline on separated learner groups. Document dataset compatibility, class performance and limitations.
- **ML-03** — Combine the estimate with the current priority factors. Keep deadline, reservation, budget, state transition and durable undo behavior. Confirm the selected plan before saving.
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
