# Design patterns in the implemented code

| Pattern | Participants | Intent and concrete use |
| --- | --- | --- |
| Observer | ViewModels, change notification subscribers, Flet views | A ViewModel exposes presentation state/notifications so views refresh from state rather than embedding domain decisions. See `docs/architecture/diagrams/pattern-observer.mmd`. |
| Adapter | Planner/AI service ports, repository/provider implementations | Typed ports adapt persistence, scheduler, and external-provider details to application contracts. Preview receipts and provider clients prevent views from knowing database/HTTP details. See `pattern-adapter.mmd`. |
| Facade | `ProductionAIStudy`, account/composition services | A focused application service sequences validation, authorization, cache access, provider call, parse, and persistence behind one operation. See `pattern-facade.mmd`. |

These patterns describe code structure; they do not permit bypassing the
service/security boundary. The static layer check and relevant regression tests
are the accompanying verification mechanisms.
