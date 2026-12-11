# Campus Café API reference

Base URL: `https://campuscafe-api-2107-cqatb2erb9eph3hq.canadacentral-01.azurewebsites.net/api`

All responses are JSON (`Content-Type: application/json`). Errors always have
the shape `{"error": "<message>"}`.

| Method | Path | Auth | Function |
|---|---|---|---|
| GET | `/health` | None | `health_check` |
| POST | `/orders` | None | `create_order` |
| GET | `/orders/{order_id}` | None | `get_order_status` |
| GET | `/orders` | Function key + `CampusCafe.Staff` | `get_all_orders` |
| POST | `/orders/{order_id}/status` | Function key + `CampusCafe.Staff` | `update_order_status` |

Non-HTTP functions (`process_order_queue`, `send_order_email`,
`nightly_order_backup`, `purge_old_customer_data`) are described in
[architecture.md](architecture.md).

## Authentication for staff endpoints

Send both headers:

```
Authorization: Bearer <Entra access token for api://<client-id>/user_impersonation>
x-functions-key: <host key "default">
```

| Result | Meaning |
|---|---|
| 401 | Function key missing or wrong (Functions runtime), or Easy Auth rejected the token (wrong audience, expired). |
| 403 | Token valid but no `CampusCafe.Staff` role, or Easy Auth is off so no principal header was added. |

A role assigned after sign-in is not in the current token. Sign out and in again.

---

## GET /health

Liveness check. Does not touch storage, so a 200 does not prove the table or
queues are reachable.

```bash
curl https://<base>/api/health
```

```json
{"status": "healthy", "message": "Campus Cafe API is running"}
```

---

## POST /orders

Create an order. Status starts at `Received`. Queues one message on
`cafe-orders` and one on `notify` (which triggers the confirmation email).

Request body:

| Field | Type | Rules |
|---|---|---|
| `customer_name` | string | Required, trimmed, 1 to 100 characters |
| `customer_email` | string | Required, at most 254 characters, must match a basic `local@domain.tld` pattern |
| `items` | array | Required, 1 to 50 entries |
| `items[].name` | string | Required, must be on the menu: `Coffee`, `Sandwich` or `Pizza` (case and surrounding spaces ignored) |
| `items[].price` | number | Optional and **never used for the total**. If sent, it must equal the menu price, so a stale or edited page is rejected instead of charging a different amount |
| `items[].quantity` | integer | Optional, default 1, at least 1; `2.0` is accepted, `2.5`, `"2"` and `true` are not. At most 20 of each menu item per order, after repeated lines are added up |

The server menu (`MENU_PRICES_CENTS` in `function_app.py`) is the only
source of prices:

| Item | Price |
|---|---|
| Coffee | $3.00 |
| Sandwich | $6.00 |
| Pizza | $8.00 |

Example:

```bash
curl -X POST https://<base>/api/orders \
  -H "Content-Type: application/json" \
  -d '{
    "customer_name": "Asha",
    "customer_email": "asha@example.com",
    "items": [
      {"name": "Coffee", "price": 3.00, "quantity": 2},
      {"name": "Pizza", "price": 8.00, "quantity": 1}
    ]
  }'
```

201 response:

```json
{
  "message": "Order placed successfully",
  "order_id": "3F9A1C2B",
  "total": 14.0,
  "status": "Received"
}
```

Errors:

| Status | `error` | Cause |
|---|---|---|
| 400 | `Invalid request data` | Body is not JSON, not an object, or a value cannot be converted |
| 400 | `Customer name is required` | `customer_name` missing or not a string |
| 400 | `Invalid customer name` | Blank after trim or over 100 characters |
| 400 | `A valid customer email is required` | Email missing or fails the pattern |
| 400 | `Your cart is empty or invalid` | `items` missing, empty or not a list |
| 400 | `Invalid item data` | An item is not an object |
| 400 | `Product name is required` | Item name missing or blank |
| 400 | `Unknown menu item` | Item name is not on the menu, e.g. `Latte` |
| 400 | `Invalid item price` | Price sent but zero, negative, infinite, NaN, boolean or not a number |
| 400 | `The price of Coffee is $3.00. Please refresh the menu and try again.` | Price sent but different from the menu price |
| 400 | `Invalid item quantity` | Quantity zero, negative, fractional, a string or boolean |
| 400 | `You can order at most 20 of each item` | More than 20 of one menu item |
| 400 | `Too many items in one order` | More than 50 entries in `items` |
| 500 | `Unable to create order` | Storage write or `cafe-orders` enqueue failed |

Notes:

- `total` is computed on the server from the menu, in whole cents. The saved
  `items` are the menu names and prices, with repeated lines merged. Example:
  the website sends three lines `Coffee x1`, `Coffee x1`, `Pizza x1`; the
  order is saved as `Coffee x2 ($3.00)`, `Pizza x1 ($8.00)`, total `14.0`.
  See [security.md S1](security.md#s1-fixed-prices-came-from-the-browser).
- If the table write succeeds and the `cafe-orders` enqueue then fails, the
  caller gets 500 but the order row exists. A retry creates a second order.
- A failure to queue the `notify` message is logged and does **not** fail the
  request; that order simply gets no confirmation email.

---

## GET /orders/{order_id}

Public order tracking. Returns no customer name or email.

```bash
curl https://<base>/api/orders/3F9A1C2B
```

200 response:

```json
{
  "order_id": "3F9A1C2B",
  "items": [
    {"name": "Latte", "price": 4.5, "quantity": 2},
    {"name": "Muffin", "price": 3.25, "quantity": 1}
  ],
  "total": 12.25,
  "status": "Preparing",
  "created_at": "2026-12-11T19:02:11.481920+00:00"
}
```

Errors: `404 Order not found`. Note that **any** exception returns 404,
including a storage outage, so a burst of 404s in logs can mean storage is
down rather than bad IDs. Check the `Order lookup failed` log line.

---

## GET /orders (staff)

All orders, newest first by `created_at`. Same item shape as above. No paging:
the whole partition is returned in one response.

```bash
curl https://<base>/api/orders \
  -H "Authorization: Bearer $TOKEN" \
  -H "x-functions-key: $KEY"
```

200 response: an array of order objects (same fields as `GET /orders/{id}`).

Errors: 401, 403 (`Access denied. Campus Cafe Staff role required.`),
500 `Unable to retrieve orders`.

---

## POST /orders/{order_id}/status (staff)

Move an order to its next status. Sends a `notify` message, which emails the
customer.

```bash
curl -X POST https://<base>/api/orders/3F9A1C2B/status \
  -H "Authorization: Bearer $TOKEN" \
  -H "x-functions-key: $KEY" \
  -H "Content-Type: application/json" \
  -d '{"status": "Preparing"}'
```

200 response:

```json
{
  "message": "Order status updated successfully",
  "order_id": "3F9A1C2B",
  "status": "Preparing"
}
```

Allowed transitions:

| From | To |
|---|---|
| Received | Preparing, Cancelled |
| Preparing | Ready, Cancelled |
| Ready | Completed, Cancelled |
| Completed | none |
| Cancelled | none |

Errors:

| Status | `error` | Cause |
|---|---|---|
| 400 | `Invalid request data` | Body is JSON but not an object |
| 400 | `Invalid JSON request` | Body is not JSON |
| 400 | `Invalid order status` | `status` missing or not a string |
| 400 | `Cannot change order status from X to Y` | Transition not allowed, including unknown values like `"Done"` |
| 401 / 403 | see Authentication | |
| 404 | `Order not found` | No order with that ID. Only returned after the key and staff role checks pass, so outsiders still get 401 / 403 |
| 500 | `Unable to update order status` | Storage error other than "not found" |

The update uses `UpdateMode.MERGE` without an ETag, so two staff clicking at
the same moment can both succeed against the same starting status; the last
write wins and the customer gets two emails.
