# StudyForge production frontend handoff

## Entering and leaving the workspace

The desktop entry point starts `DesktopLifecycle(build_accounts)` and renders first-run setup or sign-in. After sign-in, `lifecycle.open_workspace()` composes one `AcademicWorkspace` per account. Christian can reuse its existing ViewModels and `state` on every route during the redesign, including the planning and account presentation originally assigned to Arvin. The seven academic ViewModel constructors take their typed service and optional keyword `academic_state`. `PlannerViewModel` also takes initial `preferences`. Use `lifecycle.accounts` for account commands and `lifecycle.accounts.workspace_services()` for adviser commands while the matching workspace is active.

Use `accounts.current_permissions()` to decide which navigation entries and controls to offer. The response is a snapshot. Every service call still checks current permissions and record scope. Derive route targets from authorized result IDs. Reuse course and topic IDs during navigation, and clear dependent selections when a parent changes. Screens should handle empty lists, missing selections, and absent deadlines or mastery. `None` mastery means unassessed.

Opening the workspace loads persisted preferences for an account with `preferences:read`. Apply `workspace.settings.confirmed_preferences.theme` before the first render and show `workspace.settings.load_error` if restoring settings failed. Use the same Planner ViewModel for preview and save. Capture its `preview.preview_ref` before saving for the optional Submit action. Independent calls to `workspace_services()` use separate in-memory preview collections.

On sign-out, unmount all account-scoped views, release view-level subscriptions, and call `lifecycle.sign_out()`. The workspace closes its ViewModels and their subscriptions. If a direct service call raises `SessionUnavailableError`, remove the old views and call `lifecycle.require_sign_in()` with its message. For ViewModel commands, check the command result and its error state, then refresh the permission snapshot when a session may have expired. Never keep an old session's ViewModels or controls mounted after a new sign-in.

## Student registration

Christian can add the Student registration form to the signed-out view and the policy control to account administration using the existing lifecycle and account service. See the [onboarding frontend contract](account-onboarding.md#desktop-integration-for-christian) for signatures, loading behavior, errors and return-to-sign-in handling.

## Christian's academic screens

- **Courses** uses `workspace.courses`. Call `load_courses(search)`, `load_course(id)`, `create_course`, `update_course`, and `delete_course`. Render `courses`, `selected_course`, and the list, detail, and save errors. The shell already opens the existing Courses screen. Gate its route with `course:read` and its mutations with `course:write`.
- **Topics** uses `workspace.topics`. Call `load_topics(course_id, search)`, `load_topic(id)`, `create_topic`, `update_topic`, and `delete_topic`. Render `topics`, `selected_topic`, and the list, detail, and save errors. Use `topic:read` and `topic:write`.
- **Assessments** uses `workspace.assessments`. Call `load_results(topic_id, search)`, `load_result(id)`, `record_assessment_result`, `update_assessment_result`, and `delete_assessment_result`. Supply an explicit attempt number for a retake. Render `results`, `selected_result`, and the list, detail, and save errors. Use `assessment:read` and `assessment:write`.
- **Dashboard and analytics** use `workspace.dashboard`. Call `refresh()` when the screen first loads. Render `summary`, `ranked_topics`, `upcoming_assessments`, `is_loading`, `is_empty`, and `error`. The overview and capacity come from one `DashboardView`. Use `dashboard:read`.

| Workspace property | Constructor | Service |
| --- | --- | --- |
| `dashboard` | `DashboardViewModel` | `DashboardService` |
| `courses` | `CoursesViewModel` | `CourseService` |
| `topics` | `TopicsViewModel` | `TopicService` |
| `assessments` | `AssessmentsViewModel` | `AssessmentService` |
| `planner` | `PlannerViewModel` | `PlannerService` |
| `settings` | `SettingsViewModel` | `PreferencesService` |
| `undo` | `UndoViewModel` | `UndoService` |

Courses, Topics and Assessments expose `is_loading`, `is_loading_detail`, `is_saving`, `list_error`, `detail_error` and `save_error`. Course edits take the code, name and optional description. Topic edits take the title, difficulty and optional `next_assessment_on`. Assessment edits take the assessment name, attempt date, percentage and attempt number. Mutation commands return a saved record or delete receipt on success and `None` on failure.

Dashboard capacity is available on `dashboard` through `daily_budget_minutes`, `reserved_minutes` and `available_minutes`. Use the summary's `moderate_risk_topic_count` for that count.

## Arvin's planning, settings, and account screens

- **Planner and study sessions** use `workspace.planner`. Call `load_rankings`, `load_sessions`, `load_session`, `preview_plan`, `save_plan`, `create_session`, `reschedule_session`, `change_session_status`, and `delete_session`. Render `ranked_topics`, `sessions`, `selected_session`, `preview`, and `can_save`. Pass the current local date as `as_of` to `available_transitions(session, as_of=...)` for permissible choices. Use `session:read` and `session:write` for planning and session commands. Topic rankings require `topic:read`.
- **Settings** uses `workspace.settings`. Call `load_preferences()`, edit `daily_budget_minutes` and `theme`, and call `save_preferences()`. Bind to `confirmed_preferences`, `has_unsaved_changes`, `load_error`, and `save_error`. Apply the theme after confirmation. `reset_to_defaults()` edits the form pending a save. Use `preferences:read` and `preferences:write`.
- **Shared Undo** uses `workspace.undo`. Call `load_available()` on entry and `undo(id)` from a selected `available_actions` row. Display `recent_undo_id`, `is_undoing`, `list_error`, and `undo_error`. Use `undo:read` and `undo:apply`. Undo also requires the current permission to perform the underlying mutation.
- **Account administration** uses `DesktopAccounts`. `list_accounts(search)` and `get_account(user_id)` return `AccountView` with an ID, login name, masked name, active status, and role names. `create_account`, `update_account`, `set_account_active`, `reset_password`, `assign_roles`, `assign_adviser`, and `unassign_adviser` require fresh password confirmation. Keep display names masked by default. `reveal_account_name` supports a deliberate, audited reveal with fresh confirmation. Remove the revealed value on close. Clear confirmation fields promptly. Use `account:manage` for account reads and edits and `role:assign` for role and adviser assignment.
- **Student submission and adviser review** use `PlannerService` and `DashboardService`. Students can submit a saved plan with `submit_plan(preview_ref)` and track decisions through `list_plan_submissions()`. Retain the reference used for a successful save if offering a Submit button. Submitting requires `session:write`. Advisers call `list_assigned_learners()`, `advising_summary(learner_id)`, and `advising_submissions(learner_id)`, then `review_plan(submission_id, decision)` on a pending submission. Show `accepted` and `changes_requested` as choices. The review snapshot preserves the submitted session IDs and minutes. Use `advising:read` and `study_plan:review`.
- **Auditor** uses `accounts.audit_entries()` and `accounts.verify_audit_detailed()` under `audit:read`. The `AuditEventView` contains a numeric event ID, time in Unix seconds, actor ID when present, action, outcome, and optional resource identifiers. The UI and verification CLI display a safe reason and an entry ID only when the verifier can identify it. The read-only diagnostic leaves the stored chain and checkpoint untouched.

The Boolean chain verifier remains the enforcement interface for startup, sealing and recovery. A valid
checkpoint anchors its sealed entry, with no independent freshness guarantee for an unsealed suffix
or a coordinated rollback of the local database and checkpoint. Startup can refuse access before
the Auditor screen or CLI verification is available. The team records official PT09 in its authorized
disposable installation.

**PT09 engineering disclosure.** Jian supplied the instructor's private approval for AI-assisted work
across the specification. The team used that approval for AI assistance with this diagnostic, integration
and defensive regression checks. The team retains ownership of official PT09 execution, evidence and
the course disclosure.

Call `preview_plan(plan_date, budget_minutes=None)` to use the saved budget or supply an override for one plan. Bind its state to `is_previewing`, `preview_error`, `is_saving` and `save_error`. Filter sessions with `load_sessions(on_date=..., topic_id=..., status=...)` and display `is_loading_sessions`, `session_error`, `session_detail_error` and `session_save_error` as appropriate. Use `change_session_status(session_id, status, actual_minutes=None)` for an allowed transition. Settings exposes `is_loading` and `is_saving`, and Undo exposes `is_loading` and `is_undoing`. The view owns loading and error state for direct account, advising and audit calls. Those calls can return user-facing errors through `ApplicationError`.

## Model estimates and AI Study Assistant

`TopicView` and `RankedTopic` expose `mastery_percent`, `risk_level` and optional `prediction`. Render `risk_level` as the effective category and `prediction.source` when present. For a trained estimate, `RiskPrediction.probabilities` is ordered On Track, Moderate Risk, High Risk. It also carries the number of observations and optional model version and held-out metrics. `probabilities=None` means a rule-based fallback. The dashboard and planner already use the same backend values. Treat benchmark accuracy and macro F1 as dataset-level metrics.

Use `workspace.ai` when present. `AIAssistantViewModel(ai, courses, topics, assessments)` takes the AI service, Course and Topic services, and the existing Assessments ViewModel. The route uses `topic:read` with topic scope checked in the service layer. Saving practice requires `assessment:write`. Call `load_topics()` and `select(topic_id, task)` to choose a target. Bind `loading`, `error`, `result`, `score` and `saved`. `watch(render)` registers a single redraw callback. The shell can replace this callback when remounting the route. The workspace calls `close()` on teardown.

`AIRequest` carries a topic ID, `AITask`, task fields and request-specific consent. The service accepts one to six quiz questions and limits material, question and answer to 6,000, 1,000 and 2,000 characters respectively. In a Flet async event, await `generate(request)`. Offer `open_saved()` for the selected topic and task, and use `feedback_questions()` to populate the feedback question picker.

`AssistantResult` holds the task, timestamp, provider, model and either `sections` of plain-text lines or `questions` of four-option `PracticeQuestion` items. Each question has a zero-based `correct_index` and an explanation. Label saved responses with `cached` and display the original `generated_at`. Call `grade(tuple_of_option_indices)` for local quiz scoring and `save_practice()` only on explicit confirmation. Saving uses the same assessment change event that refreshes the dashboard and invalidates stale planner previews.

## Shared updates and errors

Use the ViewModel commands for academic edits so a confirmed edit publishes an `AcademicState` notification. Loaded dashboards refresh their derived metrics. The planner invalidates its draft on academic changes and applies confirmed preference budgets. Undo refreshes the affected loaded lists. Register screen refresh callbacks for routes that must redraw while mounted and release returned unsubscribe functions on unmount. Successful service calls made outside the existing ViewModel commands do not post `AcademicState` events.

Display the command's user-facing message for validation or conflict errors and retain the user's form input where appropriate. Ask for a fresh preview when a plan is stale. An unavailable action or record should leave the previous confirmed screen state intact. Handle denied actions even when a button was visible before a permission change.

## Production routes

The shell mounts Dashboard, Courses, Topics, Assessments, Study Planner, Study Sessions, Settings, Undo, Accounts, Academic Advising, Audit Records, AI Study Assistant when composed, and About. About is available to every signed-in account. The route list and action controls are derived from the current permission snapshot. The shell refreshes the snapshot during use and while idle. All operations still call the protected service layer.

The sidebar switches to a Navigate menu in narrow windows. Changing the width keeps the current screen and its input. Sign-out or expiry closes open dialogs, clears the current view and its selections, and releases subscriptions. Settings applies the theme after saving or loading a confirmed preference.

## Desktop acceptance

To start with fictional accounts, recent assessment history, and a pending adviser submission, follow the [demo seed instructions](../../README.md#fictional-demo-installation). Use a separate empty installation when testing the first-run setup form.

Run from the repository root in PowerShell. Keep the same data directory when restarting during this walkthrough.

```powershell
$studyforgeDemo = Join-Path ([IO.Path]::GetTempPath()) ("studyforge-acceptance-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $studyforgeDemo | Out-Null
$env:FLET_APP_STORAGE_DATA = $studyforgeDemo
Remove-Item Env:STUDYFORGE_AUDIT_KEY,Env:STUDYFORGE_FIELD_KEY -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe src/main.py
```

Run the following steps in the visible app with fictional accounts and records.

1. Create the first administrator and sign in. Open **Accounts**, create a learner, and use **Roles** to assign **Student**. Repeat for an **Academic Adviser** and an **Auditor**. Use **Assign adviser** to connect the adviser to the learner.
2. Sign in as the Student. In **Courses**, add a course, search by code and name, and open its **Topics** action. Add a topic with a difficulty and optional deadline. Open **Assessments** from the topic and record an attempt. Use **Retake** to verify separate attempts and **Correct** to verify an edit. A recorded zero displays as 0%, while an unassessed topic has no mastery.
3. Open **Dashboard** and compare its assessment, mastery, and deadline values to what you entered. In **Study planner**, keep today's date, enter a one-time minute budget, and generate a preview. Inspect its explanation, allocated minutes, and remaining budget. Save it explicitly. If testing Adviser review, submit the saved plan before changing the session status.
4. In **Study sessions**, filter for today. Start a planned session, then complete it with actual minutes. Check the dashboard total. Create another session manually and try **Reschedule** and **Mark missed** when eligible. A rescheduled missed session keeps its old history entry.
5. Save a new daily budget and a dark theme in **Settings**. Delete an assessment through its confirmation dialog. Close StudyForge and rerun the launch command in the same terminal. Sign in again, verify the budget and theme, then open **Undo**, select the deleted assessment, and confirm **Restore**. Verify that it returns to assessment history and the dashboard reflects the change.
6. Sign out. Sign in as another fictional Student and confirm they cannot find the first Student's course or reach Accounts, Advising, or Audit Records.
7. Sign in as the assigned Adviser. In **Academic advising**, choose the learner, inspect progress and allocations, and record a review decision. Sign in as the Auditor. In **Audit records**, filter by outcome and run **Verify integrity**.
8. As Administrator, confirm that confidential names are masked. Use **Reveal name** with password confirmation, close the dialog, and confirm the value is masked again. Verify activation, deactivation, and password-reset feedback using a disposable account.
9. With Gemini configured, use three or more scores for a fictional topic and preview a plan. In **AI Study Assistant**, run the four tasks with fictional material and consent. Grade the quiz and explicitly save the score. Check that the dashboard reflects the change and the planner requires a new preview. Restart without provider configuration and open the saved response for that topic and task.

Repeat the visible navigation, form, calendar, confirmation-dialog, and dashboard-table checks at window widths of 360 and 1280 pixels. At 360 pixels use **Navigate**. At 1280 pixels use the sidebar. In both layouts check system, light, and dark appearances, keyboard focus, wrapping, and scrolling. Use the packaged Windows app for the final packaging and acceptance checks.
