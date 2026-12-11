# Evidence

This folder holds the screenshots that prove each row in
[`docs/test-matrix.md`](../docs/test-matrix.md). Right now it is empty on
purpose: **only you can take these**, because they need your browser, your
inbox, your Microsoft sign-in and your Azure portal.

A marker will not take "it works" on trust. A screenshot with a matching order
ID, a timestamp and the expected message is what counts.

## Rules (read before you start)

1. **Use the exact file names below.** One file per row. PNG only.
2. **Never show secrets.** Before saving, crop or blur:
   the Function key, `ACS_CONNECTION_STRING`, storage keys, SAS tokens,
   and the `prompt()` box where you type the key.
   App setting *names* are fine; *values* are not.
3. **Show the time.** Keep the clock (taskbar / menu bar) or the email
   timestamp in the shot, so the order of events is provable.
4. **Use one order for the whole story.** Place one order in C-02 and reuse
   its ID in C-03, C-04, C-05, A-02 to A-05 and Z-02. Write the ID down.
5. **Fill the matrix as you go.** After each screenshot, put `Pass` and the
   date in that row of `docs/test-matrix.md`. If it fails, write `Fail` and
   what you saw. Do not fix the result to look good.

Example of a good C-03 shot: the whole email visible, subject
`Campus Cafe order #4F2A9C1B: We received your order`, the received time,
items and total. A bad one: only the subject line in the inbox list.

## Order to capture them (about 30 minutes)

Follow this order. Later rows depend on the order you place in C-02.

### Step 1: Tests (5 min)

| File | What to capture |
|---|---|
| `T-01-pytest-local.png` | Terminal after `cd backend && python -m pytest tests -v`. Last line must show `46 passed`. |
| `T-02-pytest-github-actions.png` | GitHub > Actions > "Campus Cafe Backend Tests" > latest `main` run, green tick visible. |

### Step 2: API checks (2 min)

From the repo root, in a terminal:

```bash
bash evidence/run-live-checks.sh
```

| File | What to capture |
|---|---|
| `P-api-checks.png` | Whole terminal output. Last line should be `Result: 9 passed, 0 failed` (10 if you ran P-10). |
| `P-10-api-key-without-role-403.png` | Optional but strong. Run `export CAMPUS_CAFE_FUNCTION_KEY='<key>'`, clear the screen (`clear`), run the script, screenshot, then `unset CAMPUS_CAFE_FUNCTION_KEY`. The key must not be visible. |

If any line says `FAIL`, stop and screenshot it anyway, then ask for help.

### Step 3: Customer flow (10 min)

| File | What to capture |
|---|---|
| `C-01-website-home.png` | The website, full page. |
| `C-02-order-placed.png` | Success message with the order ID and total. |
| `C-03-email-customer-received.png` | The opened customer email (check Junk). |
| `C-04-email-staff-new-order.png` | The opened "New Campus Cafe order" email in the staff inbox. |
| `C-05-track-order-received.png` | Track order result, `Status: Received`. |
| `C-06-track-order-not-found.png` | Track order with `ZZZZZZZZ`, not-found message. |
| `C-07-form-validation.png` | Error after submitting with an invalid email or empty cart. |

### Step 4: Admin flow (10 min)

| File | What to capture |
|---|---|
| `A-01-admin-redirects-to-login.png` | Private/incognito window on `/admin.html`, showing the Microsoft sign-in page and its URL. |
| `A-02-admin-orders-list.png` | Orders table with your C-02 order visible. |
| `A-03-admin-status-preparing.png` | Success message after changing it to Preparing. |
| `A-04-email-customer-preparing.png` | The "Your order is being prepared" email. |
| `A-05-track-order-preparing.png` | Track order on the website now shows `Status: Preparing`. |
| `A-06-admin-illegal-transition.png` | Error after trying to move a Completed or Cancelled order back to Preparing. |
| `A-07-admin-wrong-key-401.png` | Reload admin page, type `wrong` as the key, 401 message. |
| `A-08-admin-non-staff-403.png` | Signed in as a tenant user **without** the staff role, 403 message. If you have no second account, create a test user in Entra ID (Users > New user), do not assign the role, and sign in with it. |

### Step 5: Azure portal (10 min)

| File | What to capture |
|---|---|
| `Z-01-resource-group.png` | `rg-campus-cafe` resource list. |
| `Z-02-table-order-row.png` | `CafeOrders` row for your order ID, status Preparing. Blur the customer email if you want. |
| `Z-03-queues.png` | Queues list. |
| `Z-04-send-order-email-invocations.png` | `send_order_email` invocation history with successful runs. |
| `Z-05-entra-staff-role.png` | Enterprise app > Users and groups, your account with `CampusCafe.Staff`. |
| `Z-06-function-auth.png` | Function App > Authentication page. |
| `Z-07-app-settings-hidden.png` | Function App > Environment variables, values **hidden** (the default). Do not click "Show values". |
| `Z-08-backup-blobs.png` | `campuscafe-backups` container with recent backup files. |
| `Z-09-dr-backup-blobs.png` | DR account, `campuscafe-dr-backups` container, same file names. |

## Checklist

Tick these off. 28 files total (27 if you skip P-10).

- [ ] T-01  - [ ] T-02
- [ ] P-api-checks  - [ ] P-10 (optional)
- [ ] C-01  - [ ] C-02  - [ ] C-03  - [ ] C-04  - [ ] C-05  - [ ] C-06  - [ ] C-07
- [ ] A-01  - [ ] A-02  - [ ] A-03  - [ ] A-04  - [ ] A-05  - [ ] A-06  - [ ] A-07  - [ ] A-08
- [ ] Z-01  - [ ] Z-02  - [ ] Z-03  - [ ] Z-04  - [ ] Z-05  - [ ] Z-06  - [ ] Z-07  - [ ] Z-08  - [ ] Z-09

## Adding the screenshots

Put the PNGs in this `evidence/` folder, then:

```bash
git add evidence/*.png docs/test-matrix.md
git commit -m "Add live test evidence"
git push
```

Before `git push`, open every PNG once more and check that no key or
connection string is visible. Once pushed, it is in Git history for good.
