# Runbook: order emails not arriving

Symptom: a customer (or the staff inbox) did not get an order email.

## 1. Rule out the easy causes (2 minutes)

1. **Junk folder.** The Azure managed domain (`DoNotReply@...azurecomm.net`)
   often lands there. This is the most common "failure".
2. **Order older than 30 days.** The purge removed the customer email, so
   status emails for that order are skipped on purpose (log line
   `Order X has no customer email`).
3. **Staff email only for new orders.** `STAFF_NOTIFICATION_EMAIL` gets an
   email for `Received` only, never for status changes.

## 2. Find what happened in the logs

Application Insights > Logs:

```kusto
union traces, exceptions
| where timestamp > ago(1d)
| where operation_Name == "send_order_email"
| project timestamp, severityLevel, message, outerMessage
| order by timestamp desc
```

To follow one order (replace the ID):

```kusto
traces
| where timestamp > ago(7d)
| where message has "3F9A1C2B"
| project timestamp, operation_Name, message
| order by timestamp asc
```

What the results mean:

| You see | Cause | Fix |
|---|---|---|
| No `send_order_email` entries at all, but `create_order` logged `Notification event queued` | The function is not picking up `notify` | Is the function deployed and enabled? Is a Logic App also reading `notify` and taking the messages? |
| `create_order` logged `notification could not be queued` | Queue write failed; nothing to retry | Check storage health / managed identity role **Storage Queue Data Message Sender** |
| `ACS_CONNECTION_STRING app setting is missing` or `EMAIL_SENDER_ADDRESS ... missing` | Configuration | Add the setting (deploy runbook, last section), then replay poison messages |
| `HttpResponseError` with 401 from ACS | Connection string wrong or key rotated | Copy the current one from Communication Services > Keys |
| `HttpResponseError` with 429 / `TooManyRequests` | ACS sending quota hit | Wait, then replay. Long term: custom domain + quota increase |
| `DomainNotLinked` or sender errors | Domain not connected to the Communication Services resource, or wrong MailFrom | Communication Services > Email > Domains > Connect domain |
| `ResourceNotFound` on `get_entity` | The order row does not exist | Usually a test message; safe to delete |
| Customer email `sent` but customer says nothing arrived | Delivered by ACS, filtered by the recipient | Junk folder; ask for the exact address (typo?) |

## 3. Poison queue

After 5 failed attempts the runtime moves the message to `notify-poison`.
Nothing reads that queue; messages sit there until someone acts.

Look at it:

```bash
az storage message peek --account-name rgcampuscafebdf2 \
  --queue-name notify-poison --num-messages 32 --auth-mode login -o table
```

Each message is `{"order_id": "...", "status": "..."}`. No personal data.

## 4. Replay after the cause is fixed

Fix the cause first, or the messages go straight back to poison.

```bash
ACCOUNT=rgcampuscafebdf2
for i in $(seq 1 32); do
  MSG=$(az storage message get --account-name $ACCOUNT --queue-name notify-poison \
        --auth-mode login --visibility-timeout 60 -o json)
  [ "$(echo "$MSG" | jq length)" = "0" ] && break
  BODY=$(echo "$MSG" | jq -r '.[0].content')
  ID=$(echo "$MSG" | jq -r '.[0].id')
  RECEIPT=$(echo "$MSG" | jq -r '.[0].popReceipt')
  az storage message put --account-name $ACCOUNT --queue-name notify \
     --auth-mode login --content "$BODY" -o none
  az storage message delete --account-name $ACCOUNT --queue-name notify-poison \
     --auth-mode login --id "$ID" --pop-receipt "$RECEIPT"
  echo "replayed $BODY"
done
```

`host.json` sets `messageEncoding: none`, so the body is put back as plain
JSON, not Base64. Your user needs **Storage Queue Data Contributor**.

Before replaying, think about duplicates. Example: an order went
Received > Preparing > Ready while ACS was broken. Replaying all three sends
three emails now, the first of which says "We received your order" for an order
that is already ready. For old messages it is often better to delete them and
replay only the latest status per order.

Also: if the customer email succeeded and only the staff email failed, the
retries already re-sent the customer email up to 4 extra times. That is a
known limit of ADR 0001.

## 5. Make it visible next time

Until monitoring is set up, nobody is told when messages land in
`notify-poison`. Recommended alert: Application Insights log alert on
`exceptions | where operation_Name == "send_order_email"` with count > 0 in
15 minutes.
