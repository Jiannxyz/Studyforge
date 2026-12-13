# AASA contribution and AI-use register

**Status on 13 December 2026.** This is an AI-assisted evidence register for individual review. It records Git metadata and reported assistance. It is unsigned. It cannot establish who operated a shared device, time spent, or a contributor's understanding.

## Contributions supported by repository evidence

| Assigned area | Documented activity | Limits of the record |
| --- | --- | --- |
| Jian Alvarez, technical integration, backend, ML, Gemini and security | [Planner](https://github.com/Jiannxyz/Studyforge/commit/ec9653b), [access services](https://github.com/Jiannxyz/Studyforge/commit/e14f02c), [model](https://github.com/Jiannxyz/Studyforge/commit/a5a1c74), [AI](https://github.com/Jiannxyz/Studyforge/commit/c8da3f8), [PT09](https://github.com/Jiannxyz/Studyforge/commit/44c4c28) and [manuscript reconciliation](https://github.com/Jiannxyz/Studyforge/commit/5f5413a). | The lead also covered frontend, QA and packaging work temporarily. [Delegation](https://github.com/Jiannxyz/Studyforge/commit/e30aecc) and [dashboard table](https://github.com/Jiannxyz/Studyforge/commit/7189a9f) document that period. |
| Christian Enzo Sta. Cruz, frontend and design | [Design system](https://github.com/Jiannxyz/Studyforge/commit/cdb2da8), [onboarding](https://github.com/Jiannxyz/Studyforge/commit/604527f), [profile settings](https://github.com/Jiannxyz/Studyforge/commit/5061d76) and [PR 11 review](https://github.com/Jiannxyz/Studyforge/pull/11). | Confirm source and reuse terms for the artwork separately. |
| Arvin Joshua Opiana, planner and account presentation | [PR 8 merge](https://github.com/Jiannxyz/Studyforge/commit/b786be5) carries this Git name. | The merge metadata does not establish implementation authorship. Supply verifiable additional work and distinguish assigned tasks from actual work. |
| Victoria Casey Alano, QA and release engineering | The team's mapped account `notvi-spes` submitted [PR 14](https://github.com/Jiannxyz/Studyforge/pull/14), including the [PowerShell isolation correction](https://github.com/Jiannxyz/Studyforge/commit/52394b9). [PR 13](https://github.com/Jiannxyz/Studyforge/pull/13) records her review after merge. | GitHub associates [efc3a8f](https://github.com/Jiannxyz/Studyforge/commit/efc3a8f) and [e4bad2f](https://github.com/Jiannxyz/Studyforge/commit/e4bad2f) with a different login. Confirm attribution with the contributors. Preserve the history as recorded. |

A review submitted after integration cannot establish pre-merge approval. PRs 12, 14 and 15 lacked submitted reviews at the evidence check. No retrospective approval is asserted. Every participant must verify the entries concerning their own work.

## Scope of AI assistance

The technical lead supplied a private-message transcription reporting broad instructor permission to use AI. The earlier [project record](https://github.com/Jiannxyz/Studyforge/commit/6d2b1ce6e0db23384622a76fbbc599876af1004b) describes implementation and verification assistance. The actual message and the scope of any exception to CS 319 section 15.3 have not been independently verified here. The written brief restricts core security and specified documentation uses. Confirm acceptable use with the instructor before relying on these drafts. Keep private correspondence out of the public repository.

| Tool and requested task | Output used | Changes or verification supported by evidence |
| --- | --- | --- |
| OpenAI Codex, design and integrate the application | Python/Flet views, domain models, services, repositories and automated checks | The lead directed integration. Production tests, import checking and manual acceptance status are tracked separately. |
| Codex, implement protected operations and diagnose PT09 | Identity schema, authentication and sessions, role and ownership checks, encryption, audit diagnostics and recovery | The diagnostic preserves Boolean verification, safe failure reporting and the original integrity gate. [PR 10](https://github.com/Jiannxyz/Studyforge/pull/10) records integration. Official human verification remains open. |
| Codex, develop adaptive learning and optional provider integration | Rule-based scheduling, trained risk model integration and Gemini client | [Model card](ml/model-card.md) records proxy-data limits. Request tests check consent and bounded inputs. |
| Google Stitch design references and Codex-assisted frontend iteration | A shell and dashboard experiment followed by the earlier visual style | [Experiment](https://github.com/Jiannxyz/Studyforge/commit/a0f739b) and [reversion](https://github.com/Jiannxyz/Studyforge/commit/72ec697) distinguish the experiment from the retained UI. |
| Codex, prepare fictional data, checks, QA materials and documentation | Demo seed workflow, test support, CI investigation, diagrams, manuscript editing and release checks | Tests and archive inspection support technical claims. Actual participant evidence, review and signed work records are still required. |
| Codex, reconcile the current academic records | Eight AI-assisted IAS working files, including proposed risk scores, policy, compliance mapping, recovery targets, test references and a Git chronology. Revised UML and traceability material. | The agent compared source, tests, previously captured observations and public references. The team has yet to review, correct or replace these materials and document its decisions. |
| Gemini in the running product | Optional quiz, explanation, summarization and feedback generated for user-selected tasks | This is an application feature. It requires separate consent and validation. It supplies no human testing or authorship evidence. |

## Individual confirmation still due

For each contributor retain the actual work, evidence reference, tool and request, accepted output, personal revisions, independent verification and date of confirmation. Add any omitted tool or use. Resolve uncertainty about attribution with the contributor. Record actual signatures only after review. The [development record](dev_log.md) distinguishes commit history from the required personal entries.
