# Campus Café documentation

| Document | What it covers |
|---|---|
| [architecture.md](architecture.md) | Components, system diagram, order and status flows, staff sign-in flow, scheduled jobs, backup and DR |
| [security.md](security.md) | Trust boundaries, controls in place, open findings with fixes, data inventory and retention |
| [monitoring.md](monitoring.md) | Application Insights, the three email alerts, KQL queries, workbook, how to prove an alert fired |
| [api.md](api.md) | Every HTTP endpoint with request, response and error examples |
| [adr/0001](adr/0001-send-email-from-function-with-acs.md) | Why emails are sent by a Function with ACS, not a Logic App |
| [adr/0002](adr/0002-msal-bearer-token-for-staff-api.md) | Why staff API calls use an MSAL Bearer token, not the SWA cookie |
| [runbooks/deploy.md](runbooks/deploy.md) | Deploy frontend and backend, roll back |
| [runbooks/rotate-function-key.md](runbooks/rotate-function-key.md) | Rotate the admin function key |
| [runbooks/restore-backup.md](runbooks/restore-backup.md) | Restore orders from the nightly backup |
| [runbooks/email-failures.md](runbooks/email-failures.md) | Diagnose missing emails, inspect and replay `notify-poison` |
| [SETUP-admin-auth-and-email.md](SETUP-admin-auth-and-email.md) | One-time portal setup for Entra auth and ACS email |
