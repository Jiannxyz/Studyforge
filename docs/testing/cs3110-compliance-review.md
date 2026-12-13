# CS 3110 final checklist

Source under review is `8d9d888a68a0a340cf16b8adfb590257d0a03374`. PR 14 expanded the regression suite to 380 cases at `905716c` without changing production files. The revised December 13 brief sets the CS 3110 deadline at 11:59 PM Philippine time. This review applies §12.4 and the December 10 Word template.

| Requirement | Evidence and status |
| --- | --- |
| Front matter, abstract, revision history, contents and AI disclosure | Present in the editable manuscript. The technical lead confirmed AASA as the registered team name. The roster exception still requires confirmation. |
| SRS scope, requirement quality and verification | The catalogue has 26 functional and 14 nonfunctional IDs, with verification mapped in the CSVs. Reconcile the as-built SRS against the approved course baseline and original elicitation records. |
| Four full use cases | UC-01 to UC-04 cover assessment, planning, optional practice and assigned-adviser review. UC-05 covers the profile workflow and links to the [save and removal sequence](../srs/diagrams/sequence-profile.png). |
| Performance, usability, security and other attributes | Two performance requirements, two usability requirements and four security requirements are stated. Keyboard-only completion and independent Windows acceptance are open. The scheduler evidence records the observed performance under the measured conditions. |
| Use case, class, activity, sequence and state models | Editable sources and rendered images cover the use-case view, class model, two activity models, three sequence models and study-session states. The data model includes local profile photos. |
| RTM and verification | Five stakeholder need groups link to 40 requirements and 41 test cases. The checker records 39 passing cases and two `NOT RUN` cases. |
| C4 context, containers, layers and GoF patterns | Context and container views, layer boundaries and the Observer, Adapter and Facade mappings reference existing application components. The architecture check reports zero violations across 69 files. |
| Black-box and white-box verification | Partition and boundary cases are documented. The scheduler graph and its five abstract basis paths reference executed regression cases. |
| Estimation and risk | The checked-in PERT and risk tool outputs are genuine. Actual effort logs and a variance comparison are missing. |
| Validation, defect history and M2 | Tests and document defects are recorded separately. Representative UAT is open. The GitHub self-review issue filter contained zero labelled issues when checked. |
| Impact, ethics, learning and references | The manuscript covers advising impact, benchmark limits, educational data, optional provider consent and local storage. References identify the applicable course materials and source revision. |
| Repository and packaged prototype | The x64 candidate and hash exist. Main CI passed, but the final documentation commit must also pass CI and teammate review. Independent package verification and the final tag/release remain open. |
| Source submission and recording | Use the approved team name and verified tag. The team must record the 10–15 minute unlisted CS 3110 demo with all members, add timestamped presenter links in the permitted README-only commit, and submit the checked ZIP and links. Attach slides if used. |

[Manuscript](../CS3110_AASA_Capstone_Manuscript.pdf) · [Requirements](requirements.csv) · [Trace result](../evidence/trace_check.txt) · [Decision and acceptance checklist](../release/finalization-candidate.md)

## Human evidence handoff

Use the [UAT task sheet](uat-task-sheet.md) with at least three representative users and the [Windows checklist](../release/finalization-candidate.md#windows-x64-acceptance) on a separate computer. Record actual observations and keep personal data out of shared evidence.

| Record | Fields the owner completes |
| --- | --- |
| UAT session | Participant pseudonym and relevant role, consent, date, build SHA, task ID, success or observed error, comment and defect link. |
| Actual effort | Existing record source, contributor, task and dates, estimate and actual hours for the same work, variance and cause supported by the records. Git timestamps can confirm chronology. |
| M2 self-review | Section 8 check, dated finding, genuine reviewer, issue URL, fix commit or reason for closing and observed retest. Label the actual GitHub issue `self-review`. |
| Keyboard-only validation | OS, artifact hash, task, tab order and visible focus, action outcome and relevant evidence. Confirm performance at both target widths. |

[M2 self-review issue filter](https://github.com/Jiannxyz/Studyforge/issues?q=is%3Aissue+label%3Aself-review)
