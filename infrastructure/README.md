# Campus Cafe infrastructure (Bicep)

Everything in `rg-campus-cafe` that used to be clicked together in the portal, as code.
Nothing in this folder has been deployed. Read "Before you touch the live group" first.

## What gets created

| Module | Resources | Replaces portal step |
|---|---|---|
| `modules/monitoring.bicep` | Log Analytics workspace, Application Insights | App Insights on the Function App |
| `modules/alerts.bicep` | Email action group, 3 alerts (HTTP 5xx, function failures, poison queue), workbook. Skipped if `alertEmail` is empty | Nothing before, see `docs/monitoring.md` |
| `modules/storage.bicep` | Storage account, table `CafeOrders`, queues `cafe-orders`, `cafe-orders-poison`, `notify`, `notify-poison`, containers `campuscafe-backups` and `app-package` | `rgcampuscafebdf2` |
| `modules/dr-storage.bicep` | Canada East storage account, container `campuscafe-dr-backups` | DR account |
| `modules/static-web-app.bicep` | Static Web App (Free) | `campus-cafe-website` |
| `modules/communication.bicep` | Email Communication Service, Azure-managed sender domain, Communication Service linked to it | Setup doc Part A, steps 1-4 |
| `modules/function-app.bicep` | Flex Consumption plan, Python 3.12 Function App, system-assigned identity, app settings, CORS, optional Easy Auth | `campuscafe-api-2107`, Part A step 6, Part B steps 1, 4, 5 |
| `modules/storage-roles.bicep` | Role assignments for the app identity | Manual "Access control (IAM)" steps |

`main.bicep` wires them together. `main.bicepparam` holds the real names.
`monitoring.bicep` deploys only the monitoring and alerts modules into the live group, with the same names, see `docs/monitoring.md`.

### Security choices

- **No account keys in app settings.** The host uses `AzureWebJobsStorage__accountName` with the
  managed identity, and the code already uses `DefaultAzureCredential`. The identity gets only
  data-plane roles: Blob Data Owner, Queue Data Contributor and Table Data Contributor on the primary
  account, Blob Data Contributor on the DR account.
- **ACS connection string** is read from the Communication Service at deploy time (`listKeys()`)
  and written straight into the app setting. It never appears in Git or in deployment outputs.
- **CORS** allows only the Static Web App URL (plus anything in `extraCorsOrigins`), without credentials.
- **Easy Auth** (`enableStaffAuth`) validates staff Bearer tokens but keeps anonymous access on,
  so customers can still order. Example: a customer `POST /api/orders` works with no token; an admin
  `PATCH /api/orders/{id}/status` still needs the function key **and** a token with `CampusCafe.Staff`.

### What is still manual (and why)

- **Entra app registration, the `CampusCafe.Staff` role and assigning it to staff.** That lives in
  Microsoft Graph, not Azure Resource Manager, and needs directory admin rights. Do Part B step 2-3 of
  `docs/SETUP-admin-auth-and-email.md`, then set `entraClientId` and `enableStaffAuth = true`.
- **Function key.** Azure generates it. Read it from the portal as before.
- **Deploying code.** This only builds the empty Function App. Publish the backend with
  `func azure functionapp publish <name>` and the frontend through the existing SWA workflow.
- **SWA deployment token.** After a fresh deploy, copy it from the SWA "Manage deployment token"
  page into the GitHub secret the workflow uses.

## Validate locally (safe, touches nothing in Azure)

```bash
az bicep build --file infrastructure/main.bicep
az bicep build-params --file infrastructure/main.bicepparam
az bicep lint --file infrastructure/main.bicep
```

The `Infrastructure validation` GitHub workflow runs the same checks on every PR that touches `infrastructure/`.

## Deploy a fresh copy (recommended first use)

The cleanest proof that the code works is a second, throw-away environment. Names must be globally unique,
so override them:

```bash
az group create -n rg-campus-cafe-test -l canadacentral
az deployment group create \
  -g rg-campus-cafe-test \
  -p infrastructure/main.bicepparam \
  -p storageAccountName=cafetest$RANDOM drStorageAccountName=cafetestdr$RANDOM \
     functionAppName=campuscafe-api-test-$RANDOM staticWebAppName=campus-cafe-test \
     emailServiceName=campuscafe-email-test communicationServiceName=campuscafe-comm-test \
     environmentName=test
# delete it when done, so it costs nothing:
az group delete -n rg-campus-cafe-test --yes
```

## Before you touch the live group

Deployments are incremental: Bicep updates what it names and leaves the rest. It does **not** delete
resources, but it **can change settings** on the ones it names. So:

1. Fill every `<CHECK>` line in `main.bicepparam` with what the portal shows. The DR account name is a
   placeholder on purpose, so a deploy fails instead of making a wrong account.
2. Check the Function App's plan. This template uses **Flex Consumption**, Microsoft's current serverless
   plan. If `campuscafe-api-2107` is on the older **Consumption (Y1)** plan, a deploy will fail because a
   site cannot switch plan type in place. In that case, deploy a new Function App name with this template
   and move traffic to it, rather than forcing it onto the old one.
3. Run what-if and read every line:
   ```bash
   az deployment group what-if -g rg-campus-cafe -p infrastructure/main.bicepparam
   ```
   Example of what to look for: `~ Microsoft.Web/sites/config appsettings` with `- AzureWebJobsStorage`
   means the key-based setting would be replaced by the identity-based one. That is intended,
   but only safe after the role assignments exist.
4. Note: the `appsettings` resource **replaces the whole app-settings list**. Any setting you added by hand
   that is not in `function-app.bicep` will be removed. Add it to the template first.
5. Only then run `az deployment group create`.

## Parameters you will most likely change

| Parameter | Default | Example |
|---|---|---|
| `staffNotificationEmail` | empty | `-p staffNotificationEmail=owner@example.com` |
| `extraCorsOrigins` | `[]` | `-p extraCorsOrigins='["http://localhost:5500"]'` |
| `enableStaffAuth` / `entraClientId` | off / empty | `true` / `1111-2222-...` |
| `maximumInstanceCount` | 40 | lower it to cap cost |
| `allowSharedKeyAccess` | true | `false` once nothing needs keys |
| `deployEmail` | true | `false` to skip ACS |
