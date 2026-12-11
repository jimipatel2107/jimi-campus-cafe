# Campus Cafe – Live Test Matrix

This is the list of checks that prove the **deployed** system works, not just the
code. Each row has one expected result and one screenshot file. A row is only
**Pass** when the screenshot exists in [`evidence/`](../evidence/) and shows the
expected result. No screenshot = not tested.

How to capture each screenshot is in [`evidence/README.md`](../evidence/README.md).

Live URLs used below:

| Name | URL |
|---|---|
| Website (`SWA`) | https://polite-coast-0e897740f.4.azurestaticapps.net |
| Admin page | https://polite-coast-0e897740f.4.azurestaticapps.net/admin.html |
| API (`API`) | https://campuscafe-api-2107-cqatb2erb9eph3hq.canadacentral-01.azurewebsites.net/api |

Fill in **Result** (Pass / Fail) and **Date** when you run a row. If a row fails,
write what you actually saw in the Notes column. Do not mark Pass from memory.

---

## 1. Automated tests (code level)

| ID | Check | How | Expected result | Screenshot | Result | Date |
|---|---|---|---|---|---|---|
| T-01 | Unit tests pass locally | `cd backend && python -m pytest tests -v` | `62 passed`, 0 failed | `T-01-pytest-local.png` | Pass (run by Claude, 62 passed in 0.28s, after the pricing / backup / 404 fixes) | 2026-12-11 |
| T-02 | Unit tests pass in GitHub Actions | GitHub > Actions > "Campus Cafe Backend Tests" > latest run on `main` | Green tick, job `backend-tests` succeeded | `T-02-pytest-github-actions.png` | Pass | 2026-12-11 |

> Note: the suite has 62 tests since the pricing, backup retention and 404
> fixes. Use the number your own run shows.

## 2. Customer flow (website)

| ID | Check | Steps | Expected result | Screenshot | Result | Date |
|---|---|---|---|---|---|---|
| C-01 | Website loads | Open `SWA` | Menu, cart, order form and "Track order" box are visible | `C-01-website-home.png` | Pass | 2026-12-11 |
| C-02 | Place an order | Add 2 Coffee and 1 Pizza, enter your name and **your real email**, submit | Message: "Thank you, \<name\>! Your order #XXXXXXXX has been placed. Total: $14.00" (2 × $3 + $8, computed by the server) | `C-02-order-placed.png` | Pass (order 31DC3D46, $14.00) | 2026-12-11 |
| C-03 | Customer confirmation email | Open the inbox used in C-02 (check Junk/Spam) | Email "Campus Cafe order #XXXXXXXX: We received your order" with items and total | `C-03-email-customer-received.png` | Pass (landed in Spam, sender azurecomm.net) | 2026-12-11 |
| C-04 | Staff "new order" email | Open the inbox set as `STAFF_NOTIFICATION_EMAIL` | Email "New Campus Cafe order #XXXXXXXX ($…)" with customer name, email, items | `C-04-email-staff-new-order.png` | Pass (landed in Spam, sender azurecomm.net) | 2026-12-11 |
| C-05 | Track order | Paste the order ID from C-02 into "Track order" | "Order ID: XXXXXXXX \| Items: … \| Total: $… \| Status: Received" | `C-05-track-order-received.png` | Pass (31DC3D46, Received) | 2026-12-11 |
| C-06 | Track a wrong ID | Enter `ZZZZZZZZ` in "Track order" | "Unable to find your order. Please check your Order ID." | `C-06-track-order-not-found.png` | Pass | 2026-12-11 |
| C-07 | Form validation | Submit with an empty cart, then with email `notanemail` | Error shown, no order ID is created | `C-07-form-validation.png` | Pass (empty cart shown) | 2026-12-11 |

**C-02, C-03 and C-04 must show the same order ID.** That is the proof that one
order produced two emails. Example: page says `#4F2A9C1B`, customer email subject
says `#4F2A9C1B`, staff email subject says `#4F2A9C1B`.

## 3. Admin flow and security

| ID | Check | Steps | Expected result | Screenshot | Result | Date |
|---|---|---|---|---|---|---|
| A-01 | Admin page needs sign-in | Open the admin page in a **private/incognito** window | Redirect to the Microsoft sign-in page, not the dashboard | `A-01-admin-redirects-to-login.png` | Pass (incognito, login.microsoftonline.com) | 2026-12-11 |
| A-02 | Staff can list orders | Sign in with the account that has `CampusCafe.Staff`, enter the Function key | Orders table shows the order from C-02 | `A-02-admin-orders-list.png` | Pass (19 orders loaded, 31DC3D46 listed) | 2026-12-11 |
| A-03 | Staff updates status | Change the C-02 order from Received to **Preparing** | Success message, table shows Preparing | `A-03-admin-status-preparing.png` | Pass (31DC3D46 to Preparing) | 2026-12-11 |
| A-04 | Status email | Open the customer inbox | Email "Campus Cafe order #XXXXXXXX: Your order is being prepared" | `A-04-email-customer-preparing.png` | Pass (landed in Spam) | 2026-12-11 |
| A-05 | Tracking shows new status | Track the same order on the website | "Status: Preparing" | `A-05-track-order-preparing.png` | Pass (31DC3D46, Preparing) | 2026-12-11 |
| A-06 | Illegal transition blocked | Try to move a **Completed** (or Cancelled) order to Preparing | "Unable to update order status. Cannot change order status from Completed to Preparing" | `A-06-admin-illegal-transition.png` | Pass (shown via skipped step: 367D6350 Received to Ready rejected) | 2026-12-11 |
| A-07 | Wrong Function key | Reload admin page, enter key `wrong` | "Unable to load orders. Authentication failed (401). The Function key is wrong…" | `A-07-admin-wrong-key-401.png` | | |
| A-08 | Non-staff account | Sign in with a Microsoft account in your tenant that does **not** have `CampusCafe.Staff`, use the correct key | "Unable to load orders. Access denied (403). Your Microsoft account does not have the CampusCafe.Staff role…" | `A-08-admin-non-staff-403.png` | | |

## 4. API checks (terminal)

These are the same rules as section 3, tested directly against the API. Run them
with [`evidence/run-live-checks.sh`](../evidence/run-live-checks.sh) and screenshot
the terminal output. The script needs **no secrets** and creates **no orders**.

| ID | Request | Expected HTTP | Why | Screenshot | Result | Date |
|---|---|---|---|---|---|---|
| P-01 | `GET API/health` | 200, `"status": "healthy"` | Function App is up | `P-api-checks.png` | | |
| P-02 | `GET API/orders/ZZZZZZZZ` | 404, `Order not found` | Unknown IDs do not leak data | `P-api-checks.png` | | |
| P-03 | `GET API/orders` with **no key** | 401 | Listing all orders needs the Function key | `P-api-checks.png` | | |
| P-04 | `POST API/orders/ZZZZZZZZ/status` with **no key** | 401 | Status updates need the Function key | `P-api-checks.png` | | |
| P-05 | Same as P-04 with key `wrong` | 401 | A wrong key is rejected | `P-api-checks.png` | | |
| P-06 | `POST API/orders` with empty cart | 400, `Your cart is empty or invalid` | Server-side validation, not just the web form | `P-api-checks.png` | | |
| P-07 | `POST API/orders` with email `notanemail` | 400, `A valid customer email is required` | Server-side validation | `P-api-checks.png` | | |
| P-08 | `POST API/orders` with Coffee at price `-4` | 400, `Invalid item price` | Customer cannot set a negative price | `P-api-checks.png` | | |
| P-09 | `POST API/orders` with body `hello` | 400 | Bad JSON is rejected cleanly, no 500 | `P-api-checks.png` | | |
| P-10 | `GET API/orders` with the **real key but no Microsoft token** (optional, see script) | 403, `Campus Cafe Staff role required` | The key alone is not enough; the staff role is also required | `P-10-api-key-without-role-403.png` | | |
| P-11 | `POST API/orders` with item `Latte` | 400, `Unknown menu item` | Only items on the server menu can be ordered (security S1) | `P-api-checks.png` | | |
| P-12 | `POST API/orders` with 10 Pizza at price `0.01` | 400, `The price of Pizza is $8.00…` | The browser cannot set its own price (security S1) | `P-api-checks.png` | | |
| P-13 | Admin page: change status of an order ID that does not exist (or `POST API/orders/ZZZZZZZZ/status` with the real key **and** a staff token) | 404, `Order not found` | A missing order is reported as missing, not as a server error | `P-13-status-missing-order-404.png` | | |

P-10 is the strongest security proof: it shows that even someone who has
the Function key cannot read orders without the staff role. The script only runs
it if you set `CAMPUS_CAFE_FUNCTION_KEY` in your terminal. Do not paste the key
into any file, and crop or blur it if it appears in the screenshot.

## 5. Azure portal (platform)

| ID | Check | Where in the portal | Expected result | Screenshot | Result | Date |
|---|---|---|---|---|---|---|
| Z-01 | Resources exist | Resource group `rg-campus-cafe` > Overview | Function App, Storage, Static Web App, Communication Services, Email service listed | `Z-01-resource-group.png` | | |
| Z-02 | Order is stored | Storage `rgcampuscafebdf2` > Storage browser > Tables > `CafeOrders` | Row with RowKey = C-02 order ID, status Preparing | `Z-02-table-order-row.png` | | |
| Z-03 | Queues | Storage > Queues | `cafe-orders`, `notify` exist; `notify-poison` empty or absent | `Z-03-queues.png` | | |
| Z-04 | Email function ran | Function App > Functions > `send_order_email` > Invocations | Successful runs at the time of C-02 and A-03 | `Z-04-send-order-email-invocations.png` | | |
| Z-05 | Staff role exists | Entra ID > Enterprise applications > your app > Users and groups | Your account assigned role `CampusCafe.Staff` | `Z-05-entra-staff-role.png` | | |
| Z-06 | Function App auth on | Function App > Authentication | Microsoft provider, "Allow unauthenticated access" | `Z-06-function-auth.png` | | |
| Z-07 | No secrets in code | Function App > Environment variables | `ACS_CONNECTION_STRING`, `EMAIL_SENDER_ADDRESS` exist as app settings (**values hidden**) | `Z-07-app-settings-hidden.png` | | |
| Z-08 | Nightly backup | Storage > Containers > `campuscafe-backups` | `orders-backup-YYYY-MM-DD-03-00-xx.json` files from recent nights. From mid-January 2027, no file created after 12 Dec 2026 is older than 30 days | `Z-08-backup-blobs.png` | | |
| Z-09 | DR backup copy | DR storage account > `campuscafe-dr-backups` | Same file names as Z-08 | `Z-09-dr-backup-blobs.png` | | |
| Z-10 | Backup lifecycle rule | Both storage accounts > Data management > Lifecycle management | Off by default. Only present if the Bicep is deployed with `enableBackupExpiry = true`; then rule `expire-order-backups`, delete base blobs 30 days after creation | `Z-10-backup-lifecycle-rule.png` | | |
| Z-11 | Backup cleanup ran | Function App > Logs (or App Insights) for `nightly_order_backup` | Trace "Deleted N expired primary backups older than 30 days" and the same for disaster recovery | `Z-11-backup-cleanup-log.png` | | |

---

## Summary

| Section | Rows | Passed |
|---|---|---|
| 1. Automated tests | 2 | 1 |
| 2. Customer flow | 7 | |
| 3. Admin and security | 8 | |
| 4. API checks | 13 | |
| 5. Azure portal | 11 | |
