# Component contracts and interface boundaries

| Boundary | Input | Output | Failure behavior |
| --- | --- | --- | --- |
| View → ViewModel | User command and rendered form values | Presentation state/notification | Validation message; view does not access database directly. |
| ViewModel → service | Typed command/context | Typed DTO/result | Application error becomes presentation state. |
| Profile ViewModel → account service | Selected local image bytes or explicit removal | Confirmed picture or initials fallback for the current account | An invalid file leaves the existing picture available. The service resolves the account from the session. |
| Workspace appearance → preferences service | System, light or dark selection | Confirmed preferences | The service updates the theme with the saved budget in one transaction. Settings keeps the unsaved budget draft. |
| Service → repository | Authorised domain operation | Persisted/retrieved records | Transaction rollback on failed atomic operation; ownership/transition validation applies. |
| Planner service → pure scheduler | `TopicInput` collection and whole-minute budget | Ranked `StudyAllocation` values | Invalid budget/input rejected before persistence. |
| AI service → `LLMClient` protocol | Scoped, consented request and JSON schema | Structured response | Configuration, timeout, transport and malformed-response errors are bounded; prior cache remains protected. |
| Repository → SQLite | Parameterised query/transaction | Local rows | Constraint/transaction error translated at boundary; no view SQL. |

The only intended external runtime interface is the optional Gemini generation
endpoint, configured from runtime variables. The system does not expose a
public web API in this release. The LLM client restricts provider/model input,
uses bounded connection/read timeouts, and does not put an API key in the URL.
The provider's availability and policy are external dependencies, not guarantees
made by StudyForge.
