# StudyForge core use-case specifications

## UC-01: Record an assessment result or retake

- **Primary actor:** Student.
- **Related requirements:** REQ-F-003 through REQ-F-007; REQ-NF-DATA-01.
- **Preconditions:** The student is signed in and owns an active course and topic.
- **Main success scenario:** The student selects a topic, enters a bounded assessment name, local attempted date, score, and attempt number, then saves. The service authorizes the topic scope, validates the input, saves the attempt, returns a receipt, and confirmed shared state refreshes the assessment history and dashboard.
- **Alternate and exception flows:** Invalid values or duplicate active attempt identity are rejected without changing confirmed history. A correction updates the existing attempt; a retake receives its own attempt number.
- **Postconditions:** A valid attempt is retained; a score of zero remains an assessed score; derived mastery and priority use current active evidence.
- **Diagram and verification:** `activity-assessment.png`, `sequence-assessment.png`; TC-003 through TC-007.

## UC-02: Generate and complete an adaptive study plan

- **Primary actor:** Student.
- **Related requirements:** REQ-F-009 through REQ-F-015; REQ-NF-PERF-01; REQ-NF-RELY-01.
- **Preconditions:** The student is signed in and has an eligible date and whole-minute budget.
- **Main success scenario:** The student requests a plan preview. The service ranks current topic evidence, reserves existing open-session minutes, allocates only available whole minutes, and returns a read-only preview. The student confirms a current preview, saves it, then starts and completes an eligible session with actual minutes.
- **Alternate and exception flows:** A changed input makes the preview stale and saving is rejected. Invalid dates/budgets and ineligible state transitions are rejected. A missed session may be replaced while its missed history remains.
- **Postconditions:** Saved sessions and actual time persist, and the dashboard and subsequent priority view are refreshed from current records.
- **Diagram and verification:** `activity-plan-review.png`, `study-session-state.png`; TC-009 through TC-015 and TC-032.

## UC-03: Complete an AI-assisted practice quiz

- **Primary actor:** Student.
- **Related requirements:** REQ-F-019 through REQ-F-024; REQ-NF-PERF-02; REQ-NF-IF-01; REQ-NF-AVAIL-01.
- **Preconditions:** The student is signed in, owns the selected topic, and explicitly consents to the selected educational input leaving the installation. New generation also needs a configured provider.
- **Main success scenario:** The student chooses a quiz task, supplies educational material, gives consent, requests generation, answers the validated quiz, receives a locally calculated score, and explicitly saves a labeled practice result if desired.
- **Alternate and exception flows:** Missing consent blocks transmission. A provider, network, timeout, or schema error returns safe feedback; an earlier valid cached result remains readable. Scoring alone does not save an assessment.
- **Postconditions:** A successful validated response is encrypted and cached by account, topic, and task. Explicitly saved practice is a normal assessment attempt and invalidates affected previews.
- **Diagram and verification:** `sequence-ai.png`; TC-019 through TC-024, TC-027, TC-030, and TC-033.

## UC-04: Submit and review a study plan

- **Primary actors:** Student and assigned Academic Adviser.
- **Related requirements:** REQ-F-011, REQ-F-016, REQ-NF-SEC-02, and REQ-NF-SEC-04.
- **Preconditions:** The student has saved an eligible plan; an assigned adviser has a current authorized session.
- **Main success scenario:** The student submits a saved plan. The adviser selects an assigned learner, reads the preserved plan-session snapshot, and records an accepted or changes-requested decision.
- **Alternate and exception flows:** An unassigned adviser, unauthenticated caller, or student attempting self-review is denied through the service boundary. Revoked access stops subsequent review actions.
- **Postconditions:** The submission keeps its original snapshot and the recorded review decision is auditable.
- **Diagram and verification:** `activity-plan-review.png`; TC-011, TC-016, TC-037, and TC-039.

Whether ST3 also requires withdrawing a submitted plan or amending a recorded review remains pending instructor clarification.

## UC-05: Manage a local profile picture

- **Actor and precondition.** A signed-in account opens its own Settings.
- **Main flow.** The account selects a supported image. The profile ViewModel sends the image to the account service. After validation and storage, Settings and the workspace display the saved picture.
- **Alternate flows.** Cancelling the picker leaves the existing picture in place. An invalid image produces feedback and preserves the saved picture. The account can explicitly remove the picture.
- **Postcondition.** The saved picture returns after sign-in. Removing it restores the initials display. Other accounts continue to see their own picture or initials.
- **Diagram and verification.** [Profile sequence](diagrams/sequence-profile.png) ([Mermaid source](diagrams/sequence-profile.mmd)), REQ-F-026 and REQ-NF-SEC-03, TC-041.
