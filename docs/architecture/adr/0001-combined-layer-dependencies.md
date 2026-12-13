# ADR 0001 · Combined application layer dependencies

## Context

StudyForge runs as a local Flet application. The combined guide places authorization in the service layer for protected operations. The CS 3110 brief provides a starting layer map and asks teams to document adaptations in an ADR.

## Decision

Views render state from ViewModels and typed service contracts. ViewModels use contracts and pure academic rules. The application services use repositories for persistence and the shared security boundary for protected operations. SQLite repositories share the same pure record types and workflow rules so writes and display use consistent data.

The launchers and workspace compose the application. The account service supplies protected workspace services after sign-in. Administrative screens call the typed account port for actions that have no dedicated ViewModel. Each operation still follows the same applicable service checks. The ML package provides offline prediction without depending on Flet, HTTP, SQLite, or other application layers.

| Layer | Application dependencies |
| --- | --- |
| Views | ViewModels, selected service ports and presentation types, the ML result type, and desktop composition interfaces |
| ViewModels | Service ports, application errors, and pure academic contracts and transition rules |
| Services | Repositories, ML prediction, and the authorization, key and protected operation interfaces |
| Data | Pure service contracts, transition rules, and application errors |
| Security | Repositories, the account port, and common application errors. The account service also composes academic and AI services for a validated session. |
| ML | Standard Python libraries and ML modules |

`python tools/check_layers.py src` enforces these static import boundaries. In the managed packages it keeps Flet in Views, HTTPX in the Gemini client, and SQLite imports out of Views, ViewModels, and ML. Top-level launchers are composition entry points. The checker covers static imports. Service and integration tests verify behavior at runtime.

## Database decision

The original concept proposed PostgreSQL or Supabase. The implemented desktop release uses
SQLite in the user's StudyForge data folder. The application can start, read and update
academic records offline without a database service, server credentials or a network
connection. Course links, assessment attempts, study sessions and undo retain the existing
repository and transaction model. The standalone Windows package ships the schema and model
assets, then creates its database in user storage on first run.

Separate installations have separate records and accounts. Advisers can see assigned
learners within the same installation. There is no automatic sync or centralized deployment.
Local storage keeps routine records on the device but depends on the device's storage and
backup practices. Gemini is optional at runtime and receives only the learning input the
user approves for the current request. This records the implemented decision. Course approval
for the change from the concept requires separate confirmation.
