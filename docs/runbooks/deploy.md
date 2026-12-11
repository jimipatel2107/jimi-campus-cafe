# Runbook: deploy

## Frontend (automatic)

Any merge to `main` that changes files triggers the
"Azure Static Web Apps CI/CD" workflow, which uploads `./frontend` to the
Static Web App. Pull requests get a temporary preview URL, removed when the PR
closes.

Check: GitHub > Actions > latest "Azure Static Web Apps CI/CD" run is green,
then hard-refresh the site (Ctrl+Shift+R).

If MSAL sign-in breaks on a **preview** URL, that is expected: only the
production `auth-redirect.html` is registered as a redirect URI.

## Backend (manual today)

There is no backend deploy workflow. Deploy from your machine.

Prerequisites: Azure CLI logged in (`az login`), Azure Functions Core Tools v4,
Python 3.12.

1. Make sure tests pass on the commit you are deploying:

   ```bash
   cd backend
   python -m pip install -r requirements.txt
   python -m pytest tests -q
   ```

2. Make sure you are on up-to-date `main`:

   ```bash
   git switch main && git pull
   ```

3. Publish:

   ```bash
   cd backend
   func azure functionapp publish campuscafe-api-2107 --python
   ```

   Remote build installs `requirements.txt` on Azure. The output ends with a
   list of functions and their URLs. Expect nine: `health_check`,
   `create_order`, `get_order_status`, `update_order_status`,
   `get_all_orders`, `process_order_queue`, `nightly_order_backup`,
   `purge_old_customer_data`, `send_order_email`.

4. Smoke test:

   ```bash
   curl https://campuscafe-api-2107-cqatb2erb9eph3hq.canadacentral-01.azurewebsites.net/api/health
   ```

   Then place a real order on the site with your own email and confirm the
   confirmation email arrives (check Junk).

## If a deploy breaks production

There are no deployment slots, so rollback is "deploy the previous commit":

```bash
git switch --detach <last-good-commit>
cd backend && func azure functionapp publish campuscafe-api-2107 --python
git switch main
```

If the app does not start at all, check app settings first. A missing
`AZURE_STORAGE_ACCOUNT_NAME` stops every function from loading (it raises at
import time). Function App > Log stream shows the error within a minute of
restart.

## Settings that are not deployed by code

Changing these requires the portal or `az functionapp config appsettings set`;
a code deploy does not touch them: `AZURE_STORAGE_ACCOUNT_NAME`,
`DR_STORAGE_ACCOUNT_NAME`, `ACS_CONNECTION_STRING`, `EMAIL_SENDER_ADDRESS`,
`STAFF_NOTIFICATION_EMAIL`, CORS, Authentication (Easy Auth).
