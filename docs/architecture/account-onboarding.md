# Student account onboarding

Student self-registration is an additional StudyForge feature. It is off by default for fresh and existing installations. First-run setup still creates the first Administrator. After setup, an Administrator can enable or disable Student registration using the existing `account:manage` permission and fresh password confirmation. Other roles continue to be assigned through protected account administration.

Each installation stores accounts and the registration policy in its local SQLite database. Enabling registration or creating an account on one computer has no effect on a separate installation. The existing authenticated backup and restore workflow carries the policy, accounts and audit history with the database.

## Desktop integration for Christian

| Screen or action | Interface | Result |
| --- | --- | --- |
| First-run setup | `accounts.create_first_administrator(username=..., display_name=..., password=...)`, then `lifecycle.refresh_entry()` | Setup returns to sign-in. |
| Sign-in | `accounts.sign_in(username=..., password=...)`, then `lifecycle.open_workspace()` | The authenticated workspace opens after the service accepts the credentials. |
| Show the Student registration action | `lifecycle.student_registration_available() -> bool` | Available only on the signed-out route when the installation allows it. Read it on entry and after returning from the form. |
| Submit Student registration | `lifecycle.register_student(StudentRegistration(username=..., display_name=..., password=...)) -> None` | The account is saved. The lifecycle returns to `SIGN_IN_REQUIRED` with no workspace. Rebuild the sign-in form and show “Student account created. Sign in to continue.” |
| Read policy in account administration | `accounts.student_registration_available() -> bool` | Read the current installation setting while the administrator is signed in. |
| Change policy | `accounts.set_student_registration(enabled, confirmation=...)` | Refresh the setting from the service after success. Reuse the account administration password confirmation dialog. |

Keep the form as a view-owned route under Christian’s existing signed-out design. Offer **Back to sign-in** and keep password confirmation local to the form. Disable submission while the operation is running, show progress, and clear password and confirmation controls after submission or cancellation. On a recoverable failure, keep the username and display name so the user can correct the form. Never pass a role or permissions into registration.

For disabled registration, show “Contact your StudyForge administrator for an account.” Display the application error from `ValidationError`, `ConflictError`, `RegistrationUnavailableError`, `RegistrationRateLimitedError` or `PersistenceError`. If the policy changes while the form is open, handle `RegistrationUnavailableError`, return to sign-in, and refresh visibility. For account administration, retain the existing sign-in and session error handling for failed reauthentication and lost access. A failed policy read should show the safe storage message while keeping sign-in available.

Christian's signed-out and administrator views call these methods in the production application. Use **Accounts → Student registration policy** to enable registration with password confirmation, then sign out to use **Create Student account**. Native Windows acceptance remains a release check. [Student onboarding PR](https://github.com/Jiannxyz/Studyforge/pull/5)

## Persistence and service behavior

- The policy uses one row in `security_state`. A missing row is disabled. The service also checks the existing first-administrator marker when reading availability and provisioning.
- An enabled installation allows five submission attempts per 60-second window, shared by all launches using that database. An attempt is recorded before password hashing. Validation failures and completed registrations count toward the same limit. The limit survives restarting StudyForge. A shared installation can temporarily exhaust the window when several students register together.
- The final write rechecks policy after password processing. User creation, assignment of the existing Student role and the success audit event commit in one SQLite transaction. A duplicate active or inactive username receives the same message. [SQLite transaction isolation](https://www.sqlite.org/isolation.html) · [OWASP guidance on registration responses](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
- The account service reuses the existing username and password rules, Argon2id hashing and encrypted display-name storage. Public requests expose only the three registration fields. Unexpected payload types are rejected and audited without reading their supplied fields. Failed attempts and policy changes use the existing HMAC audit chain. Pre-login events use a null actor ID and omit account details on failure.

Administrators should enable registration only where they intend to let people with access to that installation create Student accounts. The form collects account credentials and serves installations where an Administrator can manage who has access to the computer.
