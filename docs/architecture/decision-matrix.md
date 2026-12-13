# Architecture alternative assessment

This is a transparent decision record based on the current local MVP. Scores
are a design comparison (1 low to 5 high), not empirical benchmark claims.

| Criterion | Local Flet + SQLite (implemented) | Flet + PostgreSQL/Supabase (concept option) | Browser SPA + hosted API |
| --- | ---: | ---: | ---: |
| Offline use | 5 | 2 | 1 |
| Small-team deployment simplicity | 5 | 3 | 2 |
| Central multi-user operations | 1 | 5 | 5 |
| Local data control | 4 | 3 | 2 |
| Institutional scaling | 2 | 4 | 5 |
| External infrastructure cost/operations | 5 | 2 | 2 |
| Alignment with current checked-in code | 5 | 2 | 1 |

The current implementation selected the first option because it matches the
checked-in Flet/SQLite dependency direction and permits offline local use. It
does not decide institutional deployment, cloud hosting, database approval, or
privacy governance. Those require human/instructor review before a scope change
is represented as approved.
