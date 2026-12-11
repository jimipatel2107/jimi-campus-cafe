# Runbook: rotate the admin function key

Rotate when a staff member leaves, when the key may have been shared or pasted
somewhere it should not be, or on a fixed schedule (for example each term).

The admin page uses the **host key named `default`**. It is valid for every
`FUNCTION`-level endpoint (`GET /orders`, `POST /orders/{id}/status`).

Impact: staff with the old key get 401 until they enter the new one. Customers
are not affected (their endpoints are anonymous). Removing a person's Entra
role is the faster way to cut one person off; rotating the key affects
everyone.

## Steps (Azure CLI)

1. See the current host keys (names only are enough):

   ```bash
   az functionapp keys list -g rg-campus-cafe -n campuscafe-api-2107 \
     --query "functionKeys | keys(@)"
   ```

2. Set a new random value for `default`. Leaving out `--key-value` lets Azure
   generate one:

   ```bash
   az functionapp keys set -g rg-campus-cafe -n campuscafe-api-2107 \
     --key-type functionKeys --key-name default
   ```

   The output contains the new value. Copy it straight into a password
   manager. Do not paste it into chat, a commit, or a screenshot.

3. Confirm the old key is dead (expect 401):

   ```bash
   curl -s -o /dev/null -w "%{http_code}\n" \
     -H "x-functions-key: $OLD_KEY" \
     https://campuscafe-api-2107-cqatb2erb9eph3hq.canadacentral-01.azurewebsites.net/api/orders
   ```

4. Confirm the new key passes the key check. Without a Bearer token expect
   **403** (key accepted, role missing), not 401:

   ```bash
   curl -s -o /dev/null -w "%{http_code}\n" \
     -H "x-functions-key: $NEW_KEY" \
     https://campuscafe-api-2107-cqatb2erb9eph3hq.canadacentral-01.azurewebsites.net/api/orders
   ```

5. Give the new key to staff through a password manager share.
6. Staff reload `admin.html` and enter the new key when prompted.

## Portal alternative

Function App > Functions > App keys > Host keys > `default` > Renew key value.

## Do not

- Do not rotate the `_master` key as part of this; nothing in this app uses it,
  and it grants admin access to the Functions runtime.
- Do not create per-person host keys as a substitute for Entra roles. Keys
  cannot be tied to a person in logs.
