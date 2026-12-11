# ADR 0001: Send order emails from a Function with ACS, not a Logic App

- Status: Accepted
- Date: 2026-12 (implemented in PR #1)

## Context

Customers must get an email when they place an order and when its status
changes. The backend already wrote `{"order_id", "status"}` to the `notify`
queue on every create and status change. The original plan (README) was for a
Logic App to read that queue, look up the customer and send the email. That
Logic App was never built, so no emails were sent at all.

Options considered:

| | A. Logic App (queue trigger + Table lookup + Outlook/ACS connector) | B. Python queue-trigger Function + ACS Email SDK |
|---|---|---|
| Where the logic lives | Portal designer, JSON definition not in this repo | `function_app.py`, reviewed in PRs |
| Tests | Manual runs only | Unit tests in `backend/tests` with the client mocked |
| Retries / poison | Built-in run history; poison handling must be designed | Functions runtime retries 5 times, then `notify-poison` |
| Email templates | Designer expressions | `build_order_email`, `html.escape` on every value |
| Sender | Outlook connector sends from a personal mailbox, or ACS connector | ACS managed domain `DoNotReply@...azurecomm.net` |
| Cost at this scale | Consumption Logic App, per action | Already-running Function App; ACS per email |
| Extra Azure resources | Logic App + API connection | ACS + Email Communication Service |

## Decision

Option B. `send_order_email` is a queue trigger on `notify`. It reads the order
from `CafeOrders`, builds a plain-text and HTML email, and sends it through
`azure-communication-email`. If `STAFF_NOTIFICATION_EMAIL` is set it also
emails staff for each new order. Configuration errors raise, so the message
goes to `notify-poison` instead of vanishing.

The main reason: everything else in the system is code in this repository.
Putting the one remaining workflow in a portal designer would leave it
untested, unreviewed, and invisible in Git.

## Consequences

Good:

- Email behaviour is covered by the same pytest suite and CI as the rest of
  the backend.
- One place to debug: Function logs in Application Insights.
- A personal Outlook account is never the sender.

Bad, and accepted:

- The free Azure managed domain has low sending quotas and its mail often
  lands in Junk. A custom verified domain fixes both but costs a domain.
  See [ACS service limits](https://learn.microsoft.com/azure/communication-services/concepts/service-limits).
- `ACS_CONNECTION_STRING` is a secret in app settings (security finding S7).
- Retries are per message, not per recipient. If the customer email succeeds
  and the staff email fails, the retry sends the customer email again.
  Duplicate emails are preferred over lost ones here.
- Any Logic App that also reads `notify` must be disabled, or the two compete
  for messages and each email is sent by whichever wins.
