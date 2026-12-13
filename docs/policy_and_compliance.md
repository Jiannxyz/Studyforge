# StudyForge information security policy

**Proposed operating policy for AASA review.** This AI-assisted draft applies to the local academic prototype. The university scenario is illustrative. Institutional adoption, legal review and a real data protection officer assignment have not been established. The team must record who approved the policy and when before calling it effective.

## 1. Scope and responsibility

This policy covers the Windows application, local records, optional Gemini requests, operating logs, audit evidence, key material and backups. The academic demonstration uses fictional information. Do not import class lists, actual scores, health information, official student identifiers or private correspondence.

The technical lead maintains the application and records defects. The installation Administrator manages account access and operations. The Auditor independently inspects events and integrity. An assigned Academic Adviser may inspect only the progress and submissions permitted by the assignment. Each user is responsible for their credentials, the content they enter and promptly reporting unexpected access. These functions describe the proposed organization. They do not appoint a student as an institutional privacy officer.

No real institutional deployment should start until the responsible organization has established the purpose and legal basis for each use, privacy notices, retention periods, authorized recipients, a responsible contact and an assessment of provider and device risk.

## 2. Access and identity

The operator must use an isolated installation for evaluation. Provision the first Administrator through setup and keep each subsequent identity separate. Do not share accounts. Verify the requester's identity through a trusted channel before resetting access or changing an assignment. Record the reason for privileged changes separately from credentials.

Follow the [permission matrix](security_design.md#permission-matrix). Limit roles to those needed for current duties. Student registration may be enabled by the Administrator. Students cannot assign themselves a privileged role. Keep Administrator and Auditor duties separate. A Student who is also an Adviser cannot approve their own submission. Review assignments when duties change and before a new exercise. Remove obsolete grants promptly and verify that old access has ceased.

The Administrator must confirm sensitive actions in the application and preserve a functioning administrator account. If the sole administrator is unavailable, escalate to the installation owner. Do not change the database directly to manufacture access. Close unattended workspaces, sign out after use and lock the operating system while away.

## 3. Password and session handling

Use a unique passphrase for every account. The application enforces at least 12 characters and at most 1,024 UTF-8 bytes, rejects a configured set of common values and uses Argon2id. Never put a password in assignment materials, a test transcript, an issue, a screenshot or a shared demonstration command. Demo seeding prompts the operator for passwords.

Sign-in feedback stays generic. Repeated failures are throttled. Investigate repeated denials through authorized channels. A successful sign-in creates an expiring opaque session. Reauthenticate when requested. Sign out rather than depending on the 30-minute expiry. On suspected misuse, tell the Administrator immediately. Invalidate affected access using approved account operations, assess related sessions and check the audit evidence before permitting further use.

## 4. Classification and handling

Use the [field inventory](security_design.md#field-classification) for both live data and copies. Protect exports at the highest classification they contain.

| Class | Examples | Handling rule |
| --- | --- | --- |
| Public | Approved manual, published attribution | Share only after review of permissions and accuracy. |
| Internal | Operational guidance, role catalogue | Keep within the authorized team. Review before sharing an excerpt. |
| Confidential | Account identifiers, learning history, plans and submitted work | Limit access to the individual and authorized task. Use fictional examples for assessment. |
| Restricted | Authentication material, protected fields, recovery media | Restrict OS access. Keep keys separate from backups. Never attach copies to source submissions. |

The installation database can contain readable academic records. The operating system protects the installation directory. Encryption covers specific fields. Copying the local key file with the database undermines that separation. Prefer separately managed keys where the operator can secure them. Stop and report a missing key, broken checkpoint or decryption failure. Preserve the original files for authorized recovery.

Use the [recovery schedule](bia_and_recovery.md) only after team approval. Inventory copies, confirm an authorized destination before restoring and document disposal. Retain fictional working data only until the exercise, retests and any grading review are complete. Keep only necessary redacted evidence under course instructions. The operator must arrange disposal of working directories, exported copies and backups through approved storage procedures. Archiving a course or using Undo does not erase its historical copies. Retention and deletion review are manual duties.

## 5. Optional processing and privacy

Before generating content, review the selected topic and all text that may leave the device. Do not enter identifiers or private academic material. Use the optional assistant only after the user chooses the task and confirms external processing. If the user declines, keep working locally. Never use generated feedback or a risk prediction as an authoritative grade, disciplinary decision or access decision. Review inaccurate answers before relying on them.

The following mapping uses the [Philippine Data Privacy Act](https://privacy.gov.ph/data-privacy-act/) and the [National Privacy Commission implementing rules](https://privacy.gov.ph/implementing-rules-regulations-data-privacy-act-2012/). It identifies design evidence and outstanding organizational decisions.

| Principle or safeguard | Application control | Remaining responsibility |
| --- | --- | --- |
| Transparency | Consent prompt, task selection, generated-content warnings and origin details | Explain recipients, purpose, data lifetime and complaint channel before any real use. |
| Legitimate purpose | Academic planning and assignment-limited review, with an optional study request | Document the applicable legal basis separately for each real purpose. |
| Proportionality | Task-specific request fields, scoped access and restricted display of account information | Remove unnecessary text, avoid personal material and review retained copies. |
| Organizational safeguards | Role separation, access checks and attributable audit outcomes | Review grants, assign incident contacts and record decisions. |
| Physical safeguards | Local installation and separate recovery destination | Secure the computer and removable storage, restrict access and record custody. |
| Technical safeguards | Credential hashing, session expiry, encrypted selected fields and integrity checks | Verify recovery, maintain dependencies and investigate detected anomalies. |

A local consent control alone cannot establish the lawfulness of a future deployment. The organization must review provider terms, applicable sharing arrangements, rights requests and transfer implications before introducing actual personal data.

## 6. Monitoring, incident handling and notice

The Auditor should review denials, role changes, sensitive account actions, unexplained writes and failed integrity checks after each exercise and after a reported incident. Use read-only audit verification. Operational failures belong in the bounded application log. Keep raw event payloads, tokens, secrets and private material out of shared reports. The local authentication chain can show a broken retained history. A person with control over all local files may roll back the database and its checkpoint together.

1. **Immediately on discovery**, the person who observes a suspected incident should stop affected work and privately notify the installation owner and designated incident contact. Record discovery time, affected system and symptoms. Preserve the original evidence and restrict access. Avoid sending raw records or keys.
2. **During initial containment**, the responsible Administrator should isolate affected access, preserve relevant records and inform the responsible organization's privacy officer and personal information controller without delay. If the exercise is entirely fictional, record it as a simulation. Never send a simulated report to actual affected persons or regulators.
3. **Assess promptly.** The controller, supported by the privacy officer, determines what information was involved, whether unauthorized acquisition is reasonably believed, who could be harmed, how serious the risk is and whether the notification threshold applies. Document the assessment even if notification is unwarranted. Escalate uncertainty immediately.
4. **For a breach requiring notification**, the controller must notify the National Privacy Commission and affected individuals within 72 hours of knowledge or reasonable belief of a qualifying breach, subject to the applicable rules. Track the earliest relevant awareness time including processor awareness. Do not wait for the internal review to finish. Use available facts, the approved reporting channel and any required follow-up. Explain the incident, affected information, response actions, protective steps and contact route. See [IRR Rule IX, section 38](https://privacy.gov.ph/implementing-rules-regulations-data-privacy-act-2012/) and [NPC breach reporting guidance](https://privacy.gov.ph/exercising-breach-reporting-procedures/).
5. **Before reopening**, restore only verified data, check authorization changes and confirm audit integrity. Record the cause, disposition, timeline, recovery outcomes, outstanding corrective actions and owner. Have an independent reviewer check that remediation worked. Retain the restricted incident record according to the responsible organization's requirements.

## 7. Review

Review these rules after an incident, a change to identity or data flows, a provider change, or a new release. Record the reviewer, date, risk decisions and next review point. Outstanding items include institutional authority, independent recovery custody and the team's final handling and retention decisions.
