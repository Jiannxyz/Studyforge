# StudyForge Student onboarding addendum

Student self-registration extends the product scope for one local installation. Administrator-managed identity, roles, and first-run setup retain their existing requirements.

| ID | Product requirement | Verification |
| --- | --- | --- |
| ONB-01 | New and upgraded installations default to disabled. Only a reauthenticated Administrator can change the persistent policy. | Start a fresh installation, verify the default, try the command as a Student, test an incorrect confirmation, and restart after each policy change. |
| ONB-02 | Before first-run setup or while disabled, the account service refuses self-registration. | Submit directly to the account port and verify that the installation has no new account. |
| ONB-03 | Registration accepts a username, display name and password. It creates one active account with the Student role after validation. | Submit a valid request, duplicate usernames including an inactive account, invalid passwords, and requests with role fields. Verify rollback when Student role assignment fails. |
| ONB-04 | The installation rate-limits registration and uses its existing audit and recovery controls. | Exhaust the attempt limit, restart, verify the audit chain, and restore a backup with the policy and account. |
| ONB-05 | On success the desktop returns to sign-in. A Student can sign in and access their own records through approved permissions. | Exercise the lifecycle and production services. Complete visible desktop verification after the account screens are wired. |

See the [onboarding implementation and frontend contract](../architecture/account-onboarding.md).
