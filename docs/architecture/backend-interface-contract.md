# StudyForge business data model and backend interface contract

**Status:** Approved on December 3, 2026

**Storage:** SQLite

**Application structure:** Flet View → Flet-free ViewModel → Application Service → Repository → SQLite

## 1. Business records and lifecycle

| Record | Stored business fields | Rules |
|---|---|---|
| Course | `course_id`, `code`, `name`, `description` | Code and name are required and trimmed. Code is unique among active courses within the existing course scope. |
| Topic | `topic_id`, `course_id`, `title`, `difficulty`, `next_assessment_on` | Title is unique among active topics in its course. Difficulty is 1–5, default 3. The assessment date is optional. |
| Assessment result | `result_id`, `topic_id`, `assessment_name`, `attempt_no`, `attempted_on`, `score_percent` | Each attempt has a finite score from 0–100, up to two decimal places. A retake creates a new result. A correction keeps the same result ID. Active attempts are unique by topic, normalized assessment name, and attempt number. |
| Study session | `session_id`, `topic_id`, `scheduled_date`, `planned_minutes`, `actual_minutes`, `status`, `outcome_at`, `rescheduled_from_id` | Planned duration is 1–1440 whole minutes. Completion requires actual duration in the same range. Completed and missed sessions carry an outcome timestamp. |
| Study preferences | `daily_budget_minutes`, `theme` | Defaults are 120 minutes and `system`. The daily budget accepts 0–1440 minutes. A one-time planner override leaves the saved default intact. |

The four academic records use stable positive integer IDs and support soft deletion. Normal reads exclude deleted records. Courses with active topics and topics with active results or sessions cannot be deleted. Restoration requires an active parent and must satisfy current uniqueness rules. Existing field-length limits remain as proposed: course code 20, course name 100, description 500, and topic and assessment titles 120 characters.

Academic dates are local calendar dates. Outcome timestamps are timezone-aware UTC instants. Convert an instant to the application’s local date before using it in a day-based calculation. Each service operation captures its local **as-of date** once.

## 2. Deadline and review policy

`next_assessment_on` means **the date of the topic’s next outstanding assessment**. The MVP tracks one such date per topic.

| State | Engine input | Effect |
|---|---|---|
| No outstanding assessment date | `days_remaining = None` | Deadline contributes zero. The explanation says “No assessment deadline set.” |
| Outstanding assessment due today | `days_remaining = 0` | Maximum deadline urgency. |
| Outstanding assessment overdue | Negative `days_remaining` | Maximum deadline urgency until the date is cleared or changed. |
| Outstanding assessment in the future | Positive `days_remaining` | Use the existing 14-day deadline formula. |

Recording a result leaves the date in place. A practice quiz can be recorded while an exam is still outstanding. When the outstanding assessment is finished, the student clears the date or replaces it with the next one.

For dashboard and topic rankings, the **reference date** is the captured as-of date. For a plan preview, the reference date is `plan_date`. Deadline distance and baseline review urgency use that same reference date throughout the calculation. Only evidence already recorded by the as-of date contributes. For example, a plan prepared on December 3 for December 6 treats a December 7 exam as one day away. A session merely planned for December 5 does not count as completed review.

**Engine dependency:** the current engine requires integer `days_remaining`. Supporting `None` requires changing its input validation, deadline contribution, explanation, and tests. All existing integer deadline behavior stays applicable.

## 3. Repository and frontend interfaces

Repositories expose `create`, `get`, `list`, `update`, `delete`, and `restore` for each academic entity. Preferences expose `get` and `save`. List operations return an empty list for no matches. Service operations distinguish a missing record from invalid input, a business conflict, and a persistence failure.

Use `TopicDraft` for the topic editing form. Reserve `TopicInput` for the existing learning engine. The frontend consumes the following application service contracts.

| Area | Service operations | Success results |
|---|---|---|
| Courses | `list_courses(search)`, `get_course(id)`, `create_course(draft)`, `update_course(id, draft)`, `delete_course(id)` | Lists or individual `CourseView` records, `Saved[CourseView]`, or `DeleteReceipt` |
| Topics | `list_topics(course_id, search)`, `get_topic(id)`, `create_topic(course_id, draft)`, `update_topic(id, draft)`, `delete_topic(id)` | Corresponding `TopicView` results or receipt |
| Results | `list_assessment_results(topic_id, search)`, `get_assessment_result(id)`, `record_assessment_result(topic_id, draft)`, `update_assessment_result(id, draft)`, `delete_assessment_result(id)` | Corresponding `AssessmentResultView` results or receipt |
| Sessions | `list_sessions(on_date=None, topic_id=None, status=None)`, `get_session(id)`, `create_session(topic_id, draft)`, `reschedule_session(id, draft)`, `change_session_status(id, status, actual_minutes=None)`, `delete_session(id)` | Corresponding `StudySessionView` results or receipt |
| Planning and analytics | `rank_topics(course_id=None)`, `preview_plan(plan_date, budget_minutes)`, `save_plan(preview)`, `get_dashboard_summary()` | `list[RankedTopic]`, `PlanPreview`, `PlanSaveResult`, `DashboardSummary` |
| Preferences and undo | `get_preferences()`, `save_preferences(draft)`, `list_available_undo()`, `undo(undo_id)` | `PreferencesView`, `list[UndoSummary]`, or `UndoReceipt` |

The planner’s day-level read must cover **all relevant topics** so the service can calculate reservations consistently. The frontend receives that result in one service call.

## 4. Session workflow and persistent undo

The ordinary transitions are `planned → in_progress`, `planned → missed`, `in_progress → completed`, and `in_progress → missed`. Starting or marking a session missed is allowed on or after its scheduled date. The ViewModel exposes valid transitions and explains invalid ones. The service verifies the transition against the current session before saving.

Moving a planned session preserves its ID. Rescheduling a missed session creates a new planned session linked to the original. The original keeps its missed outcome. A topic may have at most one open session on a date, and a missed session may have at most one active direct replacement.

| Undoable action | What a successful undo restores |
|---|---|
| Delete an academic record | The same record with its original ID, provided its parent and current uniqueness rules permit restoration |
| Change a session status | The prior status, actual minutes, and outcome timestamp together |
| Reschedule a planned session | Its prior date and planned duration |
| Create a replacement for a missed session | Withdraw the replacement if it is still unchanged and planned. Preserve the original missed session. |

- `Saved[T]` contains `record` and an optional `undo_id`. Each undoable action returns a non-null `undo_id`. `DeleteReceipt` contains the deleted record ID and its `undo_id`.
- `list_available_undo()` returns available actions newest first, including after restart. Each `UndoSummary` contains `undo_id`, an action label, an affected-record label, and `performed_at`. The UI can display “Undo reschedule of Graph traversal” without remembering an earlier response.
- `undo(undo_id)` checks the current record and its dependencies before applying the reversal. If a later edit, deletion, or new conflicting record prevents restoration, it returns `ConflictError` and changes nothing. A successful undo consumes the action and returns affected record IDs grouped by entity type.
- An undoable mutation and its undo reference succeed together. The human backend lead determines how the approved persistence implementation satisfies this behavior.

## 5. Adaptive-engine mapping

| Business data | Mapping |
|---|---|
| Topic ID | Convert the integer ID to its canonical decimal string for the engine. Map results back to integer IDs for the frontend. Preserve engine order. At equal priority, `"10"` precedes `"2"`. |
| Assessment history | Pass a tuple containing one percentage per active attempt. A correction replaces one value. `()` means unassessed; `(0.0,)` is assessed with zero mastery. |
| Mastery and risk | Return the engine’s `mastery_percent` and risk. Unassessed topics carry `mastery_percent=None` and provisional `Moderate Risk`. The UI displays **Not assessed** for mastery and identifies the risk as provisional if shown. |
| Review urgency | Find the most recent local date of an active recorded assessment or completed session. Baseline urgency is elapsed calendar days divided by seven, clamped to 0–1. With no review history, use 1. This seven-day interval is provisional. |
| Missed-session signal | Select the latest active completed or missed session by `outcome_at`, then by session ID. With no terminal history, use `False`. The engine applies the missed-session adjustment once. |
| Priority and explanation | Rank and allocate using the engine’s 0–1 priority. For display, expose `priority_percent = 100 × priority`. Round only for rendering. Carry the engine’s explanation through to the UI. |

Mastery, risk thresholds, the four priority weights, and allocation rounding have one implementation in the existing engine and scheduler.

## 6. Plan preview, stale detection, and save

`preview_plan(plan_date, budget_minutes)` is read-only. Accept today or a future date and a whole-minute budget of 0–1440. The MVP produces a dated list of durations; clock-time slots are outside this release.

1. Calculate `reserved_minutes` for the selected date. Planned and in-progress sessions contribute planned minutes, completed sessions contribute actual minutes, and missed sessions contribute zero.
2. Set `available_minutes = max(0, budget_minutes − reserved_minutes)`. An existing reservation total can exceed the selected budget.
3. Exclude topics that already have a planned or in-progress session on that date. Pass the remaining eligible topics and available minutes to the scheduler.
4. Include only positive allocations in the saveable preview. Set `allocated_minutes` to their sum and `unallocated_minutes = available_minutes − allocated_minutes`. A ranked topic may receive zero minutes and still appear on the dashboard.

`PlanPreview` carries the as-of date, plan date, budget, reserved/available/allocated/unallocated minutes, positive allocations, and a service-issued preview reference. Each allocation includes its topic ID, label, minutes, priority, and explanation.

`save_plan(preview)` creates all proposed sessions together or creates none. The service rechecks current planning inputs and reservations as part of the save. A preview is stale if its as-of date has rolled over or a relevant change affects eligibility, reservations, or the recommendations shown for confirmation. An unrelated edit does not invalidate it. A stale preview returns `StalePlanError` so the student can inspect a new preview before saving.

A successful save returns `PlanSaveResult` with the created session IDs, session views, and allocated total. Repeating the same successful save returns its original result. Two distinct previews competing for the same remaining minutes cannot both spend them. An empty preview is valid to display and cannot be saved.

## 7. Dashboard and shared state

| Metric | Definition |
|---|---|
| `course_count`, `topic_count` | Counts of active courses and topics in the dashboard scope |
| `assessed_topic_count`, `unassessed_topic_count` | Topics with at least one active result, and topics with none. Together they equal `topic_count`. |
| `on_track_topic_count`, `high_risk_topic_count` | Assessed topics in the corresponding engine categories. Use **On Track** as the dashboard label. |
| `average_mastery_percent` | Arithmetic mean of the unrounded mastery percentages of **assessed topics**, each topic weighted equally. Return `None` if none have been assessed. |
| `completed_study_minutes` | Sum of actual minutes for active completed sessions across all dates |
| Session and overdue counts | Count active sessions by their stored status. An overdue session is a planned session dated before the as-of date. Overdue sessions are a subset of planned sessions. |

For example, a topic with one score of 100 and another with three scores of 60 produce a dashboard average mastery of **80%**. Display rounding happens after aggregation.

The dashboard, topic detail, and planner observe shared application state. Successful mutations and undo operations invalidate the affected records, derived metrics, and previews. Failed operations preserve the last confirmed state and display the service error.

## 8. Approval and handoff

The optional-deadline engine change, future-plan reference date, seven-day review interval, and persistent undo behavior were approved on December 3, 2026. Frontend development can proceed against the agreed return types and fictional display examples. Production integration depends on the human-authored service and persistence work.
