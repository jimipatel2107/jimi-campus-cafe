# Campus Café security

Scope: what protects the system today, what is still weak, and what to do
about each weak spot. Findings come from reading the code in this repository,
not from a penetration test.

## 1. Trust boundaries

```mermaid
flowchart LR
    subgraph Internet[Untrusted: anyone on the internet]
        CU[Customer browser]
        ST[Staff browser]
    end
    subgraph Azure[Trusted: Azure subscription]
        EA[Function App Easy Auth]
        FN[Function code]
        STG[(Storage: table, queues, blobs)]
        ACS[ACS Email]
        KV[App settings<br/>ACS connection string]
    end
    CU -- anonymous HTTPS --> FN
    ST -- Bearer token + function key --> EA --> FN
    FN -- managed identity --> STG
    FN -- connection string --> ACS
    KV -.-> FN
```

Everything the browser sends is untrusted, including the item prices (see
finding S1).

## 2. Controls in place

| Area | Control | Where |
|---|---|---|
| Staff API access | Function key (`AuthLevel.FUNCTION`) **and** Entra role `CampusCafe.Staff` on `GET /orders` and `POST /orders/{id}/status` | `function_app.py` `has_staff_role` |
| Token validation | Function App Authentication (Easy Auth) validates the Bearer token's signature, issuer and audience before the code runs, then sets `X-MS-CLIENT-PRINCIPAL` | Portal, Function App > Authentication |
| Admin page | SWA serves `admin.html` / `admin.js` only to signed-in users | `staticwebapp.config.json` |
| Storage access | Managed identity, no storage keys in code | `DefaultAzureCredential` |
| Storage hardening | HTTPS only, TLS 1.2 minimum, public blob access off | `infrastructure/storage.bicep` |
| Input validation | Name 1 to 100 chars, email regex and 254-char limit, non-empty item list, finite positive price, positive whole-number quantity, booleans rejected | `create_order` |
| Status integrity | Server-side state machine, terminal states cannot change | `update_order_status` |
| Output encoding | All values in email HTML pass through `html.escape`; admin table uses `textContent`, not `innerHTML` | `build_order_email`, `admin.js` |
| Error hygiene | 500 responses return a generic message; details go to logs only | All HTTP functions |
| Data minimisation | Customer name and email removed after 30 days | `purge_old_customer_data` |
| Token storage | MSAL cache in `sessionStorage`, cleared when the tab closes | `admin.js`, `auth-redirect.js` |

Why both a key and a role: the key alone is a shared secret that every staff
member knows, so it cannot tell people apart or be revoked per person. The role
alone would work, but the key adds a second, independent check. If Easy Auth
were turned off by mistake, the `X-MS-CLIENT-PRINCIPAL` header could be forged
by the caller, and then only the key would stand in the way.

**Easy Auth must stay on, with "Allow unauthenticated access".** Off means the
role check can be forged. "Require authentication" means customers cannot
order.

## 3. Findings, by severity

Each finding gives a concrete example and a fix. None of these are fixed by
this documentation PR.

### S1. High: prices come from the browser

`create_order` trusts `price` from the request and computes `total` from it.

Example:

```bash
curl -X POST https://<function-app>/api/orders \
  -H "Content-Type: application/json" \
  -d '{"customer_name":"Test","customer_email":"t@example.com",
       "items":[{"name":"Latte","price":0.01,"quantity":10}]}'
```

This creates a valid order for ten lattes with total `$0.10`. Staff would see
the wrong total in the dashboard and the customer email.

Fix: keep a server-side menu (a dict in code or a `Menu` table), look up the
price by item name or ID, and reject unknown items.

### S2. Medium: order lookup is anonymous and IDs are short

`GET /api/orders/{id}` needs no auth. IDs are the first 8 hex characters of a
UUID4, so 32 bits. Guessing one specific order is impractical, but at a few
hundred orders someone scanning random IDs will hit real ones occasionally.
The response contains items, total, status and timestamp, **not** name or
email, so the exposure is small.

Fix if needed: return the order only when the caller also supplies the email
used at checkout, or use the full UUID.

### S3. Medium: no rate limiting on `POST /orders`

Anyone can script thousands of orders. Each one writes a row, two queue
messages and, through `send_order_email`, sends an email to **any address the
caller typed**. That makes the endpoint usable for sending spam from your ACS
domain and can exhaust the ACS sending quota.

Fix: put Azure Front Door or API Management with a rate limit in front of the
Function App, or add a CAPTCHA to checkout. At minimum, set an Azure budget
alert and an alert on ACS send volume.

### S4. Medium: function key is typed into the browser

`admin.js` asks for the host key with `prompt()` and keeps it in memory. Every
staff member has the same key, it can be copied from DevTools, and it is valid
on every `FUNCTION`-level endpoint. Rotating it means telling every staff
member the new key ([runbook](runbooks/rotate-function-key.md)).

Fix: since the Entra role already identifies the user, switch the two staff
endpoints to `AuthLevel.ANONYMOUS` and rely on Easy Auth plus the role check,
or move the key behind a SWA linked backend. This is a design change; it
needs its own PR and test.

### S5. Medium: backups keep personal data past 30 days

The purge removes names and emails from the live table, but each nightly
backup made before the purge still has them, and backups are never deleted.
The "30-day retention" claim is therefore only true for the live table.

Fix: add a blob lifecycle rule on both backup containers that deletes blobs
older than 30 days (or 35, to keep a margin). Document the chosen value.

### S6. Low: blob soft delete is off

`storage.bicep` sets `deleteRetentionPolicy.enabled: false`. One mistaken
delete of a backup blob is permanent.

Fix: enable soft delete (7 days) on both backup accounts. It costs almost
nothing at this data size.

### S7. Low: ACS uses a connection string

`ACS_CONNECTION_STRING` is a full-access secret in app settings. Anyone with
read access to the Function App configuration can send mail as the café.

Fix: store it in Key Vault and reference it with
`@Microsoft.KeyVault(SecretUri=...)`, or switch to managed identity with
`EmailClient(endpoint, DefaultAzureCredential())` and grant the Function App a
role on the Communication Services resource.

### S8. Low: any Entra or GitHub user can load the admin page shell

SWA role `authenticated` lets any signed-in user download `admin.html` and
`admin.js`. They contain no secrets and the API still refuses them, so this is
cosmetic. Tightening it needs SWA custom roles (Standard plan).

## 4. Data inventory

| Data | Stored in | Personal? | Kept for |
|---|---|---|---|
| Customer name, email | `CafeOrders` | Yes | 30 days in the live table; indefinitely in backups (S5) |
| Items, total, status, timestamps | `CafeOrders` | No | Indefinitely |
| Queue messages | `cafe-orders`, `notify` | No (IDs only, plus items/total) | Until processed; poison messages until deleted |
| Logs | Application Insights | Order IDs, no names or emails in log statements | Workspace retention (default 90 days) |
| Staff identity | Entra ID | Yes | Managed by the tenant |

## 5. Data retention

Example of how the purge works. An order created on 1 November at 10:00 UTC
keeps the customer's name and email until the purge run on 2 December at
04:00 UTC (the first run where the order is more than 30 days old). After that
the row still has items, total and status, and any later status change sends
no customer email because there is no address left.

## 6. Secrets checklist

- Never commit: function keys, `ACS_CONNECTION_STRING`, storage keys, SWA
  deployment token.
- Safe to commit: tenant ID, client ID, API scope in `auth-config.js`, the
  Function App URL.
- SWA deployment token lives in GitHub secret
  `AZURE_STATIC_WEB_APPS_API_TOKEN_POLITE_COAST_0E897740F`.
