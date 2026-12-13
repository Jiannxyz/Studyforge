# Changelog

This changelog follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
The first planned release is 1.0.0.

## [Unreleased]

### Added

- Desktop application scaffold and automated development checks.
- Production workspace with Dashboard, Courses, Topics, Assessments, Planner, Study Sessions, Settings, Undo and About.
- Assessment retakes, explainable study recommendations and study-session tracking.
- Local preferences and durable undo across restarts.
- First-run setup, role-aware account administration, academic advising and an audit viewer.
- Offline supervised risk estimates from recent assessment scores, with source and evaluation details.
- AI Study Assistant with practice quizzes, explanations, summaries, feedback and encrypted offline responses.
- Administrator-controlled Student self-registration, a public About view, and password-confirmed policy changes.
- Source-run fictional demo seeding for all four roles, including an adviser assignment and reviewable plan.
- CS 3110 layer and traceability checks with project-specific engineering reference data.
- Dashboard DataTable for the computed risk distribution of active topics, including unassessed topics.
- CS 3110 manuscript and engineering package with updated verification evidence and a Windows candidate acceptance checklist.
- Account-scoped local profile pictures with upload, replacement and removal in Settings.

### Changed

- Refresh the workspace and dashboard while retaining the computed risk table. The workspace appearance selector saves the theme without replacing the study budget.
- Reconcile the CS 3110 manuscript, diagrams, scan reports and evidence with application source `8d9d888`.

- Apply the HTML-derived Flet design to entry and workspace screens.
- Document the combined setup, integration options, local data, release workflow, and project license.
- Use a persistent desktop sidebar and compact navigation on narrow windows.
- Refine the desktop palette and sign-in layout. Place Planner previews and AI responses beside their inputs at wider widths.
- Use a green light and dark palette, an account avatar menu, grouped workspace navigation and a filterable Dashboard priority queue.
- Surface trained-model and fallback details, assessment retakes, and account recovery guidance.

### Fixed

- Clear the recent undo notice when the corresponding action has been restored or is no longer available.
- Limit Gemini prompts to fields relevant to the selected task and handle malformed provider responses.
- Record sanitized network, provider and SQLite failures in the bounded local operational log.
- Keep all four AI learning tasks reachable on narrow windows with a task selector.

### Security

- Update the development-only pytest pin to 9.0.3 for PYSEC-2026-1845.
- Report the first identifiable audit integrity failure and a safe diagnostic category to authorized Auditors and through the recovery CLI.
