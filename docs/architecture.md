# Campus Café architecture

This document describes the system as it is built in this repository today
(`backend/function_app.py`, `frontend/`, `infrastructure/storage.bicep`).
Where something is configured by hand in the Azure portal and not in code,
it says so.

## 1. Components

| Component | Azure resource | What it does |
|---|---|---|
| Customer site + admin dashboard | Static Web App `campus-cafe-website` | Serves `frontend/` (HTML/CSS/JS). Deployed by GitHub Actions on every push to `main`. |
| API + background jobs | Function App `campuscafe-api-2107` (Python 3.12, Canada Central) | 5 HTTP functions, 2 queue triggers, 2 timer triggers. |
| Order store | Table `CafeOrders` in storage account `rgcampuscafebdf2` | One row per order, `PartitionKey = "CampusCafe"`, `RowKey = order ID`. |
| Order queue | Queue `cafe-orders` | Written on every new order, read by `process_order_queue`. |
| Notification queue | Queue `notify` (+ `notify-poison`) | Written on every new order and every status change, read by `send_order_email`. |
| Primary backups | Blob container `campuscafe-backups` (Canada Central) | Nightly JSON snapshot of the orders table. |
| DR backups | Blob container `campuscafe-dr-backups` in a second storage account (Canada East, name in `DR_STORAGE_ACCOUNT_NAME`) | Same snapshot, other region. |
| Email | Azure Communication Services + Email Communication Services (Azure managed domain) | Sends customer status emails and the optional staff new-order email. |
| Identity | Microsoft Entra ID app registration (client ID in `frontend/auth-config.js`) | Signs staff in, issues access tokens carrying the `CampusCafe.Staff` app role. |

The Function App reaches Table, Queue and Blob storage with its **managed
identity** (`DefaultAzureCredential`), not with account keys. The queue
*triggers* use the `AzureWebJobsStorage` connection.

## 2. System diagram

```mermaid
flowchart LR
    subgraph Browser
        C[Customer<br/>index.html + script.js]
        S[Staff<br/>admin.html + admin.js<br/>MSAL]
    end

    subgraph SWA[Static Web App]
        FE[Static files<br/>admin.html requires login]
    end

    subgraph Entra[Microsoft Entra ID]
        AR[App registration<br/>role CampusCafe.Staff]
    end

    subgraph FA[Function App campuscafe-api-2107]
        EA[App Service Authentication<br/>Easy Auth]
        H1[GET /health]
        H2[POST /orders]
        H3[GET /orders/id]
        H4[GET /orders<br/>key + staff role]
        H5[POST /orders/id/status<br/>key + staff role]
        Q1[process_order_queue]
        Q2[send_order_email]
        T1[nightly_order_backup<br/>03:00 UTC]
        T2[purge_old_customer_data<br/>04:00 UTC]
    end

    subgraph ST[Storage rgcampuscafebdf2 - Canada Central]
        TB[(Table CafeOrders)]
        QO[[Queue cafe-orders]]
        QN[[Queue notify]]
        QP[[notify-poison]]
        BK[(Blob campuscafe-backups)]
    end

    DR[(DR storage - Canada East<br/>campuscafe-dr-backups)]
    ACS[Azure Communication<br/>Services Email]
    INBOX[Customer / staff inbox]

    C --> FE
    S --> FE
    S -- sign in, get token --> AR
    C -- fetch --> H2 & H3
    S -- Bearer token + x-functions-key --> EA
    EA --> H4 & H5
    H2 --> TB
    H2 --> QO
    H2 --> QN
    H3 --> TB
    H4 --> TB
    H5 --> TB
    H5 --> QN
    QO --> Q1
    QN --> Q2
    Q2 --> TB
    Q2 --> ACS --> INBOX
    Q2 -. 5 failed attempts .-> QP
    T1 --> TB
    T1 --> BK
    T1 --> DR
    T2 --> TB
```

## 3. Order lifecycle

### 3.1 Placing an order

```mermaid
sequenceDiagram
    autonumber
    actor Cust as Customer
    participant Site as script.js
    participant API as create_order
    participant Tbl as CafeOrders
    participant QO as cafe-orders
    participant QN as notify
    participant Mail as send_order_email
    participant ACS as ACS Email

    Cust->>Site: Submit cart, name, email
    Site->>API: POST /api/orders
    API->>API: Validate name, email, items, price, quantity
    API->>Tbl: create_entity (status Received)
    API->>QO: send {order_id, items, total}
    API->>QN: send {order_id, status: Received}
    Note right of API: A failure here is logged,<br/>the order still returns 201
    API-->>Site: 201 {order_id, total, status}
    QN-->>Mail: queue trigger
    Mail->>Tbl: get_entity(order_id)
    Mail->>ACS: begin_send (customer)
    opt STAFF_NOTIFICATION_EMAIL set
        Mail->>ACS: begin_send (staff, new order)
    end
```

Important detail: the `notify` message carries only `order_id` and `status`.
`send_order_email` reads the customer's name and email from the table at send
time. If the 30-day purge has already removed them, no customer email is sent.

### 3.2 Status changes

Allowed transitions are enforced in `update_order_status`:

```mermaid
stateDiagram-v2
    [*] --> Received
    Received --> Preparing
    Received --> Cancelled
    Preparing --> Ready
    Preparing --> Cancelled
    Ready --> Completed
    Ready --> Cancelled
    Completed --> [*]
    Cancelled --> [*]
```

Example: an order in `Ready` can go to `Completed` or `Cancelled`. A request to
move it back to `Preparing` gets `400 Cannot change order status from Ready to
Preparing`. Every accepted change writes a `notify` message, so the customer
gets one email per change.

## 4. Staff authentication flow

There are two separate sign-ins, and both are needed.

1. **Static Web Apps login** (cookie on `*.azurestaticapps.net`). It only
   decides whether the browser may download `admin.html` and `admin.js`
   (`staticwebapp.config.json`, role `authenticated`).
2. **MSAL access token** for the API. The Function App lives on
   `*.azurewebsites.net`, so the SWA cookie never reaches it. `admin.js` gets
   an Entra access token for `api://<client-id>/user_impersonation` and sends
   it as `Authorization: Bearer`.

```mermaid
sequenceDiagram
    autonumber
    actor Staff
    participant SWA as Static Web App
    participant Admin as admin.js (MSAL)
    participant Entra as Entra ID
    participant Redir as auth-redirect.html
    participant Easy as Function App Easy Auth
    participant Fn as get_all_orders / update_order_status

    Staff->>SWA: GET /admin.html
    SWA-->>Staff: 302 /.auth/login/aad (if no SWA cookie)
    Staff->>SWA: back to /admin.html with SWA cookie
    Staff->>Admin: Click Refresh Orders
    Admin->>Admin: acquireTokenSilent
    alt no account or token expired
        Admin->>Entra: loginRedirect / acquireTokenRedirect
        Entra-->>Redir: redirect with auth code
        Note over Redir: Public page, so SWA does not<br/>intercept the return trip
        Redir->>Redir: handleRedirectPromise, token to sessionStorage
        Redir-->>Admin: location.replace(/admin.html)
        Admin->>Admin: acquireTokenSilent (now succeeds)
    end
    Admin->>Admin: prompt() for Function key (once per page load)
    Admin->>Easy: GET /api/orders<br/>Authorization: Bearer token<br/>x-functions-key
    Easy->>Easy: Validate token signature, issuer, audience
    Easy->>Fn: Forward with X-MS-CLIENT-PRINCIPAL header
    Fn->>Fn: Function key check (runtime), then has_staff_role()
    alt role CampusCafe.Staff present
        Fn-->>Admin: 200 orders
    else role missing
        Fn-->>Admin: 403
    end
```

Why `auth-redirect.html` exists: the Entra redirect URI used to be
`/admin.html`. That page requires an SWA login, so SWA sometimes bounced the
Entra response to its own login and MSAL never saw the auth code. Returning to
a public page first fixes that (PR #3).

What `has_staff_role` checks, in order: the `X-MS-CLIENT-PRINCIPAL` header is
present, it is valid Base64 JSON, `auth_typ` is `aad`, and one claim of type
`roles` (or the `role_typ` the principal declares, or the long WS-Fed role URI)
equals `CampusCafe.Staff`.

## 5. Scheduled jobs

| Function | Schedule (NCRONTAB, UTC) | Toronto time | What it does |
|---|---|---|---|
| `nightly_order_backup` | `0 0 3 * * *` | 22:00 EST / 23:00 EDT | Dumps every row of `CafeOrders` to `orders-backup-YYYY-MM-DD-HH-MM-SS.json` in both regions (without name and email for orders older than 30 days), then deletes backup files older than 30 days in both regions. |
| `purge_old_customer_data` | `0 0 4 * * *` | 23:00 EST / 00:00 EDT | Removes `customer_name` and `customer_email` from orders older than 30 days (`UpdateMode.REPLACE`). |

## 6. Backup and disaster recovery

```mermaid
flowchart LR
    TB[(CafeOrders<br/>Canada Central)] -->|03:00 UTC daily| FN[nightly_order_backup]
    FN -->|1. upload| P[(campuscafe-backups<br/>Canada Central)]
    FN -->|2. upload| D[(campuscafe-dr-backups<br/>Canada East)]
    D -. restore runbook .-> R[(Restore target table)]
    P -. restore runbook .-> R
```

- **Format:** one JSON array per night, every property of every order.
  Customer name and email are included only for orders 30 days old or newer.
- **Retention:** 30 days for backups created from 12 December 2026. Each run
  deletes such `orders-backup-*` files once they are older than 30 days, in
  both containers. Backups from before that date are kept. An optional Bicep
  lifecycle rule (`enableBackupExpiry`, off by default) can do the same. `overwrite=False`,
  so a name collision fails instead of replacing a backup.
- **Order of writes:** primary first, then DR. If the DR upload fails the
  function raises, the primary file already exists, and the error shows in
  logs. Timer triggers are not retried, so the DR copy for that night is
  simply missing until the next run.
- **RPO:** up to 24 hours. Orders placed after 03:00 UTC are not in any backup
  until the next night.
- **RTO:** manual. Following [restore-backup.md](runbooks/restore-backup.md)
  takes roughly 15 to 30 minutes for the current data size (tens of rows).
- **Tested:** a restore of 12 records into `CafeOrdersDRTest` from the Canada
  East copy matched all 12 order IDs (see README). Production was not touched.

Known limits (honest list):

- The primary storage account is `Standard_LRS` and blob soft delete is
  **off** (`storage.bicep`). Deleting a backup blob is permanent.
- Backups created from 12 December 2026 are deleted after 30 days, so from
  mid-January 2027 you cannot restore to a point more than about 30 days back
  (older pre-change backups excepted). See [security.md S5](security.md#s5-fixed-backups-kept-personal-data-past-30-days).
- Only the primary storage account is in Bicep. The DR account, Function App,
  ACS, SWA and Entra app are configured by hand.
- Queues are not backed up. Messages in flight during a regional outage are
  lost; the order rows themselves are not.

## 7. Configuration (app settings)

| Setting | Required | Used by |
|---|---|---|
| `AZURE_STORAGE_ACCOUNT_NAME` | Yes, app fails to start without it | Table, queue and blob clients |
| `AzureWebJobsStorage` | Yes | Queue and timer triggers |
| `DR_STORAGE_ACCOUNT_NAME` | Yes for backups | `nightly_order_backup` |
| `ACS_CONNECTION_STRING` | Yes for email | `send_order_email` (secret) |
| `EMAIL_SENDER_ADDRESS` | Yes for email | `send_order_email` |
| `STAFF_NOTIFICATION_EMAIL` | No | Staff new-order email |

Frontend configuration lives in `frontend/auth-config.js` (tenant ID, client
ID, API scope; public identifiers, not secrets) and the `API_BASE_URL`
constant at the top of `script.js` and `admin.js`.
