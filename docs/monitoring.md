# Monitoring and alerts

Function App `campuscafe-api-2107` had no Application Insights and no alerts, so
a failed order email or a broken nightly backup was invisible unless someone
went looking. This adds:

| Piece | Resource name | What it does |
|---|---|---|
| Log Analytics workspace | `campuscafe-api-2107-logs` | Stores the telemetry, 30-day retention, 1 GB/day cap |
| Application Insights | `campuscafe-api-2107-ai` | Receives requests, traces and exceptions from the Function App |
| Action group | `ag-campuscafe-email` | Emails `jimipatel2107@gmail.com` |
| Alert 1 (Sev 1, metric) | `alert-campuscafe-http-5xx` | API returned any HTTP 5xx in the last 5 min |
| Alert 2 (Sev 2, log) | `alert-campuscafe-function-failures` | Any function execution failed, any trigger |
| Alert 3 (Sev 1, log) | `alert-campuscafe-poison-queue` | A message was moved to `cafe-orders-poison` or `notify-poison` |
| Workbook | "Campus Cafe API health" | One-page dashboard with the queries below |

Files:

- [`infrastructure/modules/alerts.bicep`](../infrastructure/modules/alerts.bicep): action group, the three alerts, the workbook.
- [`infrastructure/modules/monitoring-workbook.json`](../infrastructure/modules/monitoring-workbook.json): workbook layout.
- [`infrastructure/modules/monitoring.bicep`](../infrastructure/modules/monitoring.bicep): workspace and Application Insights (shared with `main.bicep`).
- [`infrastructure/monitoring.bicep`](../infrastructure/monitoring.bicep): entry point that deploys **only** monitoring into the live group, using the same names as `main.bicepparam`, so it never creates a second Application Insights.

`main.bicep` also deploys the alerts when `alertEmail` is set (it is, in `main.bicepparam`).

## Why these three alerts

Each one catches a failure the others can miss:

- **HTTP 5xx (metric).** Comes from the Function App platform, not from
  Application Insights. If the App Insights link breaks or the daily cap is hit,
  this one still fires. Example: Table Storage is down, `POST /api/orders`
  returns 500, you get an email within about 5 minutes.
- **Function failures (log).** Covers the triggers that never return HTTP: the
  `cafe-orders` and `notify` queue triggers and the 03:00 UTC backup and purge
  timers. Example: `nightly_order_backup` throws at 03:00, the alert fires on
  the next evaluation. HTTP 4xx results (bad input, order not found) are
  excluded, because those are the client's fault, not an outage.
- **Poison queue (log).** A queue message that fails 5 times is moved to
  `<queue>-poison` and is never retried. For `notify` that means a customer did
  not get their email. Example: the Azure Communication Services sender
  address is removed, every email fails 5 times, each message lands in
  `notify-poison`, you get one alert per poisoned queue per window.

Honest limitation: Azure Monitor has no per-queue "message count" metric. The
storage account's `QueueMessageCount` is account-wide and only updated about
once an hour, so it cannot tell `notify-poison` apart from `cafe-orders`.
Alert 3 therefore watches for the moment a message is *moved* to a poison
queue (the Functions host logs it), not the queue length. Messages that were
already in a poison queue before you deploy this will not alert; check those
by hand once (see "Check existing poison messages" below).

## Deploy

Prerequisites: Azure CLI logged in (`az login`) to the subscription that holds
`rg-campus-cafe`.

```bash
# 1. Preview. Nothing changes. Expect only "Create" lines, no "Modify"/"Delete".
az deployment group what-if \
  -g rg-campus-cafe \
  -f infrastructure/monitoring.bicep

# 2. Create the monitoring resources. Does not touch the Function App.
#    Use this, not main.bicep, until you have done the checks in infrastructure/README.md.
az deployment group create \
  -g rg-campus-cafe \
  -f infrastructure/monitoring.bicep \
  --query properties.outputs
```

If your Function App is not in `canadacentral`, add
`-p location=<its region>`.

### Link the Function App

Check first whether it already sends to some App Insights:

```bash
az functionapp config appsettings list \
  -g rg-campus-cafe -n campuscafe-api-2107 \
  --query "[?starts_with(name, 'APPINSIGHTS') || starts_with(name, 'APPLICATIONINSIGHTS')]"
```

If that returns `[]`, set the connection string. `appsettings set` adds or
updates one setting and keeps all others. This restarts the Function App (a
few seconds of cold start):

```bash
CONN=$(az monitor app-insights component show \
  -g rg-campus-cafe -a campuscafe-api-2107-ai \
  --query connectionString -o tsv)

az functionapp config appsettings set \
  -g rg-campus-cafe -n campuscafe-api-2107 \
  --settings "APPLICATIONINSIGHTS_CONNECTION_STRING=$CONN"
```

If it returned an older `APPINSIGHTS_INSTRUMENTATIONKEY`, delete that setting
after setting the connection string, so data does not go to two places.

Portal alternative: Function App > **Settings > Application Insights** >
**Enable** > **Select existing resource** > `campuscafe-api-2107-ai` > Apply.

### Confirm the action group email

Azure sends "You've been added to an Azure Monitor action group" to the
address. No click is needed, but if it went to spam, mark it not spam so the
real alerts arrive in the inbox.

## How to prove an alert fired

### Test 1: email delivery (2 minutes, no side effects)

Portal > **Monitor > Alerts > Action groups** > `ag-campuscafe-email` >
**Test action group** > sample type "Metric alert - static threshold" > **Test**.
Screenshot the test result page showing "Success" and the email in your inbox.

### Test 2: function failure + poison queue (about 15 minutes)

> **Outdated since PR 11.** `send_order_email` now skips an order ID that does not exist instead of failing, so this message no longer causes a failure or a poison message, and no alert fires. That is the intended behaviour. To prove that alert emails work, use a temporary log alert on `get_order_status` 404s (query: `requests | where operation_Name == "get_order_status" and resultCode == "404" | summarize Hits = count()`), look up `ZZZZZZZZ` three times, wait for the email, then delete the rule. Done on 2026-12-11, see `evidence/M-02-alert-fired-email.png`.

This makes `send_order_email` fail on purpose with an order ID that does not
exist. No customer is emailed and no data changes.

1. Portal > Storage account `rgcampuscafebdf2` > **Queues** > `notify` >
   **Add message**. Paste the text below and **untick "Encode the message body
   in Base64"** (the app reads plain JSON, see `host.json`):

   ```json
   {"order_id": "ALERT-TEST-DOES-NOT-EXIST", "status": "Received"}
   ```

   CLI alternative:

   ```bash
   az storage message put --account-name rgcampuscafebdf2 --auth-mode login \
     -q notify --content '{"order_id": "ALERT-TEST-DOES-NOT-EXIST", "status": "Received"}'
   ```

2. `send_order_email` calls `table_client.get_entity`, which throws
   `ResourceNotFoundError`. The runtime retries 5 times, then moves the message
   to `notify-poison`.
3. Within 5 to 15 minutes you get two emails: "Campus Cafe: function execution
   failures" (dimension `FunctionName = send_order_email`, value 5) and
   "Campus Cafe: message moved to poison queue" (`PoisonQueue = notify-poison`).
4. Evidence to capture:
   - Monitor > **Alerts**: both alerts listed as Fired.
   - The two alert emails.
   - Application Insights > **Logs**, the poison query below returning the row.
   - Storage > Queues > `notify-poison` showing the test message.
5. Clean up: delete the test message from `notify-poison`. In Monitor >
   Alerts, set the two alerts to **Closed** (log alerts here do not auto-resolve
   so that you always see them).

### Test 3: HTTP 5xx

There is no safe way to make the live API return 500 on purpose without
changing code or breaking storage access, so do not force it. Evidence for this
alert is the rule itself (Monitor > Alerts > **Alert rules** > `alert-campuscafe-http-5xx`,
showing condition `Http5xx > 0`, scope `campuscafe-api-2107`, action group) plus
Test 1, which proves the same action group delivers. If you want to see it
fire anyway, temporarily edit the rule to `Http2xx > 0`, call
`GET /api/health`, wait for the email, then change it back.

## KQL queries

Run these in Application Insights > **Logs**. All use the Application Insights
table names (`requests`, `traces`, `exceptions`). If you query the Log
Analytics workspace directly instead, the tables are `AppRequests`,
`AppTraces`, `AppExceptions`, with slightly different column names.

**Calls, failures and p95 duration per function (last 24 h)**

```kusto
requests
| where timestamp > ago(24h)
| summarize Calls = count(), Failed = countif(success == false),
            P95ms = round(percentile(duration, 95), 0) by Function = operation_Name
| extend FailureRatePct = round(100.0 * Failed / Calls, 1)
| order by Failed desc, Calls desc
```

Example reading: `create_order | Calls 40 | Failed 0 | P95ms 820` means every
order in the last day succeeded and 95% finished in under 0.82 s.

**Exactly what alert 2 sees**

```kusto
requests
| where timestamp > ago(1h)
| where success == false
| where not(resultCode startswith "4")
| summarize Failures = count() by FunctionName = operation_Name
```

**Exactly what alert 3 sees**

```kusto
traces
| where timestamp > ago(1d)
| where message has "MaxDequeueCount" and message has "-poison"
| extend PoisonQueue = extract(@"queue '([^']+)'", 1, message)
| project timestamp, PoisonQueue, message
```

**Why did a function fail? (join failure to its exception and logs)**

```kusto
let failed = requests
| where timestamp > ago(1d) and success == false
| project operation_Id, Function = operation_Name, timestamp;
failed
| join kind=leftouter (exceptions | project operation_Id, type, outerMessage) on operation_Id
| project timestamp, Function, type, outerMessage, operation_Id
| order by timestamp desc
```

**Order emails sent vs failed per hour**

```kusto
requests
| where timestamp > ago(7d)
| where operation_Name == "send_order_email"
| summarize Sent = countif(success == true), Failed = countif(success == false) by bin(timestamp, 1h)
| render timechart
```

**Did the nightly backup and purge run?**

```kusto
requests
| where timestamp > ago(7d)
| where operation_Name in ("nightly_order_backup", "purge_old_customer_data")
| project timestamp, Function = operation_Name, success, DurationSec = round(duration / 1000, 1)
| order by timestamp desc
```

If a day is missing here, the timer did not run at all, which no failure alert
can catch. Check this weekly.

## Workbook

The deployment creates a shared workbook "Campus Cafe API health". Open it at
Application Insights `campuscafe-api-2107-ai` > **Workbooks**, or Monitor >
**Workbooks**. It has a time range picker and these tiles: calls and failures
per function, failed executions over time, HTTP status codes over time, latest
exceptions, poison queue moves, emails sent vs failed, and backup and purge
runs. To change it, edit `infrastructure/monitoring-workbook.json` and
redeploy, or edit in the portal and copy the JSON back via **Advanced Editor**.

## Check existing poison messages

Alert 3 only sees new moves. Check what is already there once:

```bash
az storage message peek --account-name rgcampuscafebdf2 --auth-mode login -q notify-poison --num-messages 32
az storage message peek --account-name rgcampuscafebdf2 --auth-mode login -q cafe-orders-poison --num-messages 32
```

(`--auth-mode login` needs the "Storage Queue Data Reader" role on the
account. Without it, use `--account-key` or the portal Queues blade.)

## Sampling

`backend/host.json` now excludes both `Request` and `Exception` from adaptive
sampling, so every failed execution and every exception is recorded. Traces can
still be sampled under heavy load; at this app's traffic Application Insights
keeps 100%.

## Cost

Rough, check the [Azure Monitor pricing page](https://azure.microsoft.com/pricing/details/monitor/)
for your region: telemetry is billed per GB ingested (this app produces far
less than the 1 GB/day cap; the first 5 GB per billing account each month have
historically been free). The metric alert is a few cents a month. Each log
search alert is billed per month based on how often it runs; 5-minute
frequency costs more than 15-minute. To lower cost, redeploy with
`-p logAlertFrequency=PT15M`.

## Remove it

```bash
az functionapp config appsettings delete -g rg-campus-cafe -n campuscafe-api-2107 \
  --setting-names APPLICATIONINSIGHTS_CONNECTION_STRING
az monitor scheduled-query delete -g rg-campus-cafe -n alert-campuscafe-function-failures --yes
az monitor scheduled-query delete -g rg-campus-cafe -n alert-campuscafe-poison-queue --yes
az monitor metrics alert delete -g rg-campus-cafe -n alert-campuscafe-http-5xx
az monitor action-group delete -g rg-campus-cafe -n ag-campuscafe-email
az monitor app-insights component delete -g rg-campus-cafe -a campuscafe-api-2107-ai
az monitor log-analytics workspace delete -g rg-campus-cafe -n campuscafe-api-2107-logs --yes
```

The workbook can be deleted from Monitor > Workbooks.
