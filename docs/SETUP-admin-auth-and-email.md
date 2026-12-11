# Setup: admin status updates + order confirmation emails

The code changes on this branch are only half the fix. Both features depend on
Azure settings that live outside the repo. Do every step below, in order.
Never paste keys or connection strings into chat or commit them to Git.

Names used below (from the README): Function App `campuscafe-api-2107`,
resource group `rg-campus-cafe`, site `https://polite-coast-0e897740f.4.azurestaticapps.net`.

---

## Part A: Order confirmation emails

### Why it was broken
`create_order` only dropped `{"order_id": ..., "status": "Received"}` into the
`notify` queue. Nothing in this repo ever read that queue or sent an email.
The README expected a Logic App to do it, and marks that work as "outstanding".
So the email was never sent. It was not failing, it simply did not exist.

### What the code does now
New function `send_order_email` (queue trigger on `notify`) looks up the order
in `CafeOrders` and sends the email with **Azure Communication Services (ACS) Email**.
It sends on every status change (Received, Preparing, Ready, Completed, Cancelled).
If `STAFF_NOTIFICATION_EMAIL` is set, that address also gets a
"New Campus Cafe order #XXXX" email (customer name, email, items, total) for
every new order. Status changes go to the customer only.
If settings are missing it raises an error, so you will see it in logs and the
message ends up in `notify-poison` instead of disappearing silently.

### What you must configure
1. Azure portal > Create a resource > **Email Communication Services**.
   Resource group `rg-campus-cafe`. Create it.
2. Open it > **Provision domains** > **Add domain** > **Azure managed domain**.
   Wait until it shows as verified. Open the domain and note the **MailFrom**
   address, for example `DoNotReply@1a2b3c4d-....azurecomm.net`.
3. Create a resource > **Communication Services**. Same resource group. Create it.
4. Open the Communication Services resource > **Email** > **Domains** >
   **Connect domain** > pick the email service and the Azure managed domain from step 2.
5. Communication Services resource > **Settings > Keys** > copy the
   **Primary connection string**.
6. Function App `campuscafe-api-2107` > **Settings > Environment variables** >
   **App settings** > add:
   - `ACS_CONNECTION_STRING` = the connection string from step 5
   - `EMAIL_SENDER_ADDRESS` = the MailFrom address from step 2
   - `STAFF_NOTIFICATION_EMAIL` = the inbox that should get a "New order"
     email for every order placed (for example, the cafe owner's Gmail).
     Optional. Leave it out and only customers get emails.

   Click **Apply**, then **Confirm** (the app restarts).
7. If you ever built a Logic App that reads the `notify` queue, **disable it**.
   Otherwise it and the Function will compete for the same messages.
8. Deploy the backend (see Part C).

Reality check: the free Azure managed domain has low sending limits and emails
from it often land in **Junk/Spam**. Fine for a student project; check spam first.

---

## Part B: "Authentication failed. Check the Function key and Microsoft staff access."

### Why it was broken
- The admin page runs on `*.azurestaticapps.net`. The API runs on
  `*.azurewebsites.net`. Your Microsoft sign-in is a cookie on the Static Web
  App domain only. The browser never sends it to the Function App.
- The backend (`has_staff_role`) only allows the request if the
  `X-MS-CLIENT-PRINCIPAL` header contains role `CampusCafe.Staff`. That header
  is added by **Function App Authentication** (Easy Auth), and only when the
  request carries a valid Microsoft token. No token reached it, so the backend
  returned 403, and the page showed that generic message.
- Example: you sign in at `/admin.html` and see the page fine, because Static
  Web Apps let you in. You click Update. The request to `campuscafe-api-2107...`
  arrives with a correct function key but no identity at all, so you get 403.

### What the code does now
`admin.js` uses MSAL (Microsoft's sign-in library, bundled as
`frontend/msal-browser.min.js`, v4.30.0) to get an access token for your API
and sends `Authorization: Bearer <token>` plus the function key. The error
message now tells you **which** part failed:
- **401** = wrong Function key, or the Function App rejected the token (audience mismatch).
- **403** = signed in, but no `CampusCafe.Staff` role, or Function App Authentication is off.

### What you must configure
1. Function App > **Settings > Authentication**.
   - If a Microsoft provider already exists, click its app registration link and reuse it.
   - If not: **Add identity provider** > Microsoft > "Create new app registration".
   - **Unauthenticated requests: Allow unauthenticated access.** This is critical.
     If you choose "Require authentication", customers cannot place or track orders.
2. In that **app registration** (Microsoft Entra ID > App registrations):
   - **App roles** > Create app role: Display name `Campus Cafe Staff`,
     Allowed member types `Users/Groups`, Value **`CampusCafe.Staff`** (exact spelling), Enabled.
   - **Authentication** > Add a platform > **Single-page application** >
     Redirect URI `https://polite-coast-0e897740f.4.azurestaticapps.net/auth-redirect.html`
     (the public page Microsoft returns to before it forwards you to admin.html).
   - **Expose an API**: confirm the Application ID URI is `api://<client-id>` and a
     scope exists (portal-created apps have `user_impersonation`). Copy the full
     scope, for example `api://1111-2222-.../user_impersonation`.
   - **Overview**: copy **Application (client) ID** and **Directory (tenant) ID**.
3. Microsoft Entra ID > **Enterprise applications** > same app > **Users and groups** >
   Add user/group > select your staff account(s) > role **Campus Cafe Staff** > Assign.
4. Function App > Authentication > edit the Microsoft provider > **Allowed token audiences**
   must include `api://<client-id>`.
5. Function App > **API > CORS** > add
   `https://polite-coast-0e897740f.4.azurestaticapps.net`. Leave
   "Enable Access-Control-Allow-Credentials" off (no longer needed). Save.
6. Edit `frontend/auth-config.js` and fill in tenant ID, client ID and scope
   from step 2. These are public IDs, not secrets, so committing them is fine.
   Push to `main` and the Static Web App redeploys automatically.
7. Function key: Function App > **Functions > App keys** > copy the `default`
   host key. Enter it when the admin page asks. Do not commit it.
8. Sign out fully and sign back in after assigning the role. Roles are baked into
   the token when it is issued, so an old token will still get 403.

Security note: if Function App Authentication is **off**, anyone with the function
key could forge the `X-MS-CLIENT-PRINCIPAL` header. Step 1 is not optional.

---

## Part C: Deploy

- **Frontend** deploys automatically when changes reach `main` (Static Web Apps workflow).
- **Backend** has no deploy workflow in this repo. Deploy it yourself, for example
  from the `backend` folder: `func azure functionapp publish campuscafe-api-2107`
  (Azure Functions Core Tools), or with the VS Code Azure Functions extension.
  The new dependency `azure-communication-email` is in `requirements.txt`.

## Part D: How to check it works

1. Place an order with your own email. Within about a minute you should get
   "Campus Cafe order #XXXX: We received your order" (check spam), and the
   `STAFF_NOTIFICATION_EMAIL` inbox should get "New Campus Cafe order #XXXX".
   If not: Function App > `send_order_email` > **Monitor/Logs**, and check the
   `notify-poison` queue in storage account `rgcampuscafebdf2`.
2. Open `/admin.html`, click Refresh Orders. You may be redirected once to
   Microsoft sign-in. Then change an order to Preparing and click Update.
   You should see "successfully updated" and get a "being prepared" email.
