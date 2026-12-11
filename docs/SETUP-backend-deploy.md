# Backend auto-deploy: one-time setup

The workflow `.github/workflows/backend-deploy.yml` deploys `backend/` to the
Function App `campuscafe-api-2107` every time a change under `backend/` lands
on `main`. It runs four jobs in order, and any failure stops the ones after it:

| Job | What it does |
|---|---|
| Run backend tests | `pytest backend/tests`. A failing test blocks the deploy. |
| Build deployment package | Installs `requirements.txt` into `.python_packages` and zips `backend/` (tests excluded). |
| Deploy to Azure Functions | Logs in to Azure with OIDC and pushes the zip with `Azure/functions-action`. |
| Smoke test live API | Checks `GET /api/health` is healthy, `GET /api/orders` without a key is `401`, and all 9 functions are loaded. |

It logs in to Azure with **OpenID Connect (OIDC)**: GitHub proves to Azure
"I am a workflow running on `main` of `jimipatel2107/jimi-campus-cafe`", and
Azure trusts that. No password or publish profile is stored in GitHub.

Until you finish the steps below, the deploy job fails at
"Log in to Azure". Tests and the build still run. Nothing in Azure changes.

Time needed: about 10 minutes.

---

## Step 1. Create a managed identity for GitHub

This is the "user" GitHub will act as inside Azure.

1. Open <https://portal.azure.com>.
2. In the top search bar type **Managed Identities** and open it.
3. Click **+ Create**.
4. Fill in:
   - **Subscription**: the one that holds `rg-campus-cafe`
   - **Resource group**: `rg-campus-cafe`
   - **Region**: `Canada Central`
   - **Name**: `id-campuscafe-github-deploy`
5. Click **Review + create**, then **Create**. Wait for "Your deployment is complete".
6. Click **Go to resource**. On the **Overview** page, copy these two values into a notepad:
   - **Client ID** (a GUID like `1a2b3c4d-...`)
   - **Subscription ID**
7. For the tenant ID: search **Microsoft Entra ID** in the top bar, open it, and copy **Tenant ID** from its Overview page.

## Step 2. Let GitHub's `main` branch use that identity

Still on `id-campuscafe-github-deploy`:

1. Left menu: **Settings > Federated credentials**.
2. Click **+ Add credential**.
3. **Federated credential scenario**: choose **GitHub Actions deploying Azure resources**.
4. Fill in exactly:
   - **Organization**: `jimipatel2107`
   - **Repository**: `jimi-campus-cafe`
   - **Entity**: `Branch`
   - **Based on selection** (branch name): `main`
   - **Name**: `github-main`
5. Check that the **Subject identifier** shown reads exactly:
   `repo:jimipatel2107/jimi-campus-cafe:ref:refs/heads/main`
6. Click **Add**.

Because the subject is tied to `main`, a workflow on any other branch, a fork,
or a pull request cannot log in as this identity.

## Step 3. Give the identity permission to deploy (to the Function App only)

1. Search **Function App** in the top bar and open `campuscafe-api-2107`.
2. Left menu: **Access control (IAM)**.
3. Click **+ Add > Add role assignment**.
4. On the **Role** tab, stay on **Job function roles**, search **Website Contributor**, select it, click **Next**.
5. **Assign access to**: choose **Managed identity**.
6. Click **+ Select members**. In the panel:
   - **Managed identity**: `User-assigned managed identity`
   - Pick `id-campuscafe-github-deploy`, click **Select**.
7. Click **Review + assign**, then **Review + assign** again.

Scope matters here: this role is on the Function App only, not the resource
group or subscription. GitHub can deploy code and read the app's hostname, but
cannot touch the storage account, Static Web App, or anything else.

Role assignments can take up to 5 minutes to apply.

## Step 4. Add the three IDs to GitHub

These are IDs, not passwords, so they go in **Variables**, not Secrets.
(Microsoft's own sample uses `vars.` too. Putting them in Secrets would not
make anything safer and would hide them from logs you may need to debug.)

1. Open <https://github.com/jimipatel2107/jimi-campus-cafe/settings/variables/actions>
   (or: repo **Settings > Secrets and variables > Actions > Variables** tab).
2. Click **New repository variable** three times:

| Name | Value |
|---|---|
| `AZURE_CLIENT_ID` | Client ID from Step 1.6 |
| `AZURE_TENANT_ID` | Tenant ID from Step 1.7 |
| `AZURE_SUBSCRIPTION_ID` | Subscription ID from Step 1.6 |

Names must match exactly, uppercase.

## Step 5. Run it once by hand

1. Open <https://github.com/jimipatel2107/jimi-campus-cafe/actions/workflows/backend-deploy.yml>.
2. Click **Run workflow**, leave branch as `main`, click the green **Run workflow**.
3. All four jobs should go green within about 4 minutes. Open **Smoke test live API**
   and you should see `Attempt 1: OK` and `All expected functions are loaded.`
4. Take a screenshot of the green run for your evidence folder.

After that, every merge to `main` that changes `backend/` deploys by itself.

---

## If something fails

| Error text in the log | Cause | Fix |
|---|---|---|
| `Login failed ... Not all values are present` | A GitHub variable is missing or misnamed. | Redo Step 4. Check spelling. |
| `AADSTS700213` or `AADSTS70021: No matching federated identity record found` | Subject in Step 2 does not match. | Redo Step 2. Owner, repo and branch are case-sensitive. |
| `AuthorizationFailed` / `does not have authorization to perform action` | Role missing or not applied yet. | Check Step 3, wait 5 minutes, rerun. |
| Deploy step fails mentioning `AzureWebJobsStorage`, `WEBSITE_RUN_FROM_PACKAGE` or a blob upload | On a Linux Consumption plan the action uploads the zip to the app's storage account. If `AzureWebJobsStorage` is identity-based (no connection string), that upload can fail. I could not check your plan type from here. | Send me the log and your plan type (Function App > Overview > **Plan type**). The fix depends on the plan. |
| `GET /api/health did not return healthy` | App failed to start after deploy. | Portal > Function App > **Log stream**, then **Diagnose and solve problems**. Usually a missing package in `requirements.txt`. |
| `Function X is not loaded in Azure` | A function failed to import, or a function was renamed. | If you renamed or removed a function on purpose, update the list in the last step of `backend-deploy.yml`. |
| `Expected 401 from GET /api/orders without a key` | Someone changed `get_all_orders` to anonymous. | That exposes staff data. Revert the auth level. |

## Rolling back

Every deploy is a commit. To roll back, revert the bad commit on `main`
(GitHub PR page > **Revert**) and merge the revert. The workflow redeploys the
previous code.

## Manual deploys

`func azure functionapp publish` and VS Code still work, but the next push
to `main` overwrites whatever you published by hand. Treat `main` as the
source of truth.

## Removing the automation

Delete the federated credential (Step 2) or the role assignment (Step 3).
GitHub immediately loses access. Nothing else needs cleaning up.
