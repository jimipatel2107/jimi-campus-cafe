# Runbook: restore orders from a backup

Use when `CafeOrders` is damaged (rows deleted, bad bulk update) or the
primary region is down.

**Rule: always restore into a new table first and check it. Only touch
`CafeOrders` after the check passes.** This is how the DR test was done
(`CafeOrdersDRTest`, 12 of 12 records matched).

## 1. Pick the backup

Backups are written nightly at 03:00 UTC as
`orders-backup-YYYY-MM-DD-HH-MM-SS.json` Backups created from 12 December 2026 are deleted after 30 days; older
ones are kept until someone deletes them.

| Situation | Use |
|---|---|
| Canada Central healthy, data damaged | `campuscafe-backups` in `rgcampuscafebdf2` |
| Canada Central storage unavailable | `campuscafe-dr-backups` in the DR account (`DR_STORAGE_ACCOUNT_NAME`) |

Pick the newest file **from before** the damage. Example: a bad bulk update at
14:00 UTC on 10 December means the 03:00 UTC 10 December file is the right
one, and orders placed between 03:00 and 14:00 that day are not in it.

```bash
ACCOUNT=rgcampuscafebdf2           # or the DR account name
CONTAINER=campuscafe-backups       # or campuscafe-dr-backups

az storage blob list --account-name $ACCOUNT --container-name $CONTAINER \
  --auth-mode login --query "[].name" -o tsv | sort | tail -5

az storage blob download --account-name $ACCOUNT --container-name $CONTAINER \
  --auth-mode login --name orders-backup-2026-12-10-03-00-01.json \
  --file backup.json
```

`--auth-mode login` needs the **Storage Blob Data Reader** role (or higher) on
that account for your own user.

## 2. Restore into a check table

Save as `restore_orders.py` outside the repo. It upserts, so running it twice
is safe.

```python
import json, sys
from azure.identity import DefaultAzureCredential
from azure.data.tables import TableServiceClient, UpdateMode

account, table_name, path = sys.argv[1], sys.argv[2], sys.argv[3]

with open(path) as f:
    rows = json.load(f)

service = TableServiceClient(
    endpoint=f"https://{account}.table.core.windows.net",
    credential=DefaultAzureCredential(),
)
table = service.create_table_if_not_exists(table_name)

for row in rows:
    table.upsert_entity(row, mode=UpdateMode.REPLACE)

print(f"Restored {len(rows)} rows into {table_name}")
```

```bash
pip install azure-data-tables azure-identity
python restore_orders.py rgcampuscafebdf2 CafeOrdersRestore backup.json
```

Your user needs **Storage Table Data Contributor** on the target account.

## 3. Check

```bash
python - <<'EOF'
import json
from azure.identity import DefaultAzureCredential
from azure.data.tables import TableServiceClient
backup = {r["RowKey"] for r in json.load(open("backup.json"))}
t = TableServiceClient("https://rgcampuscafebdf2.table.core.windows.net",
                       credential=DefaultAzureCredential()).get_table_client("CafeOrdersRestore")
restored = {e["RowKey"] for e in t.query_entities("PartitionKey eq 'CampusCafe'")}
print("backup", len(backup), "restored", len(restored), "match", backup == restored)
EOF
```

Expected: `match True`. Spot-check two or three orders in Storage Browser.

## 4. Put the data back into production

Only after step 3 passes:

```bash
python restore_orders.py rgcampuscafebdf2 CafeOrders backup.json
```

This overwrites rows with the same order ID and re-adds deleted ones. It does
**not** remove orders created after the backup; they stay as they are.

Known side effects:

- Backups no longer contain name and email for orders older than 30 days at
  backup time, but a restored row can still be slightly past 30 days old with
  its details (it was under 30 days when backed up). The next 04:00 UTC purge
  run removes them. Until then, do not share exports of the table.
- Statuses go back to what they were at backup time. No emails are sent by the
  restore itself.

## 5. If Canada Central is down entirely

Restoring data is not enough: the Function App also runs in Canada Central,
and there is no standby. Realistic options, in order of effort:

1. Wait for the region to recover (usually the right call for a student
   project).
2. Create a storage account + Function App in Canada East, restore into it
   with the steps above, deploy the backend, update `API_BASE_URL` in
   `script.js` and `admin.js`, and redeploy the frontend.

## 6. Clean up

Delete `CafeOrdersRestore` and the local `backup.json` (it contains personal
data):

```bash
az storage table delete --account-name rgcampuscafebdf2 --name CafeOrdersRestore --auth-mode login
rm backup.json
```
