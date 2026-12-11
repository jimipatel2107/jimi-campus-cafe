
import base64
import azure.functions as func
import json
import uuid
import os
import logging
import math
import re

from datetime import datetime, timezone, timedelta
from azure.identity import DefaultAzureCredential
from azure.data.tables import TableServiceClient, UpdateMode
from azure.storage.queue import QueueServiceClient
from azure.storage.blob import BlobServiceClient


app = func.FunctionApp()


# --------------------------------------------------
# AZURE STORAGE - MANAGED IDENTITY
# --------------------------------------------------

storage_account_name = os.environ.get("AZURE_STORAGE_ACCOUNT_NAME")

if not storage_account_name:
    raise ValueError("AZURE_STORAGE_ACCOUNT_NAME is missing")

credential = DefaultAzureCredential()


# --------------------------------------------------
# AZURE TABLE STORAGE
# --------------------------------------------------

table_service = TableServiceClient(
    endpoint=f"https://{storage_account_name}.table.core.windows.net",
    credential=credential
)

table_name = "CafeOrders"

table_service.create_table_if_not_exists(
    table_name=table_name
)

table_client = table_service.get_table_client(
    table_name=table_name
)


# --------------------------------------------------
# AZURE QUEUE STORAGE
# --------------------------------------------------

queue_service = QueueServiceClient(
    account_url=f"https://{storage_account_name}.queue.core.windows.net",
    credential=credential
)

queue_client = queue_service.get_queue_client("cafe-orders")
notification_queue_client = queue_service.get_queue_client("notify")


# --------------------------------------------------
# AZURE BLOB STORAGE - PRIMARY BACKUPS
# CANADA CENTRAL
# --------------------------------------------------

blob_service = BlobServiceClient(
    account_url=f"https://{storage_account_name}.blob.core.windows.net",
    credential=credential
)

backup_container_name = "campuscafe-backups"

backup_container_client = blob_service.get_container_client(
    backup_container_name
)


# --------------------------------------------------
# AUTHENTICATION - MICROSOFT ENTRA STAFF ROLE
# --------------------------------------------------

STAFF_ROLE = "CampusCafe.Staff"


def has_staff_role(req: func.HttpRequest) -> bool:
    """
    Check the Microsoft Entra role supplied by App Service Authentication.

    Easy Auth provides X-MS-CLIENT-PRINCIPAL as Base64-encoded JSON.
    Requests without a valid principal or staff role are rejected.
    """

    principal_header = req.headers.get(
        "X-MS-CLIENT-PRINCIPAL"
    )

    if not principal_header:
        return False

    try:
        decoded = base64.b64decode(
            principal_header,
            validate=True
        )

        principal = json.loads(
            decoded.decode("utf-8")
        )

        if not isinstance(principal, dict):
            return False

        # Only accept Microsoft Entra authenticated identities.
        if principal.get("auth_typ", "").lower() != "aad":
            return False

        claims = principal.get("claims", [])

        if not isinstance(claims, list):
            return False

        role_claim_type = principal.get(
            "role_typ",
            "roles"
        )

        accepted_claim_types = {
            role_claim_type,
            "roles",
            "http://schemas.microsoft.com/ws/2008/06/identity/claims/role"
        }

        for claim in claims:

            if not isinstance(claim, dict):
                continue

            claim_type = claim.get("typ")
            claim_value = claim.get("val")

            if (
                claim_type in accepted_claim_types
                and claim_value == STAFF_ROLE
            ):
                return True

        return False

    except (
        ValueError,
        TypeError,
        UnicodeDecodeError,
        json.JSONDecodeError
    ):
        logging.warning(
            "Invalid Microsoft Entra client principal received"
        )
        return False


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def get_order_items(entity):
    try:
        return json.loads(entity.get("items", "[]"))
    except (TypeError, json.JSONDecodeError):
        return []


def format_order(entity):
    return {
        "order_id": entity["RowKey"],
        "items": get_order_items(entity),
        "total": float(entity.get("total", 0)),
        "status": entity.get("status", "Received"),
        "created_at": entity.get("created_at", "")
    }


def valid_email(email):
    if not isinstance(email, str):
        return False

    if len(email) > 254:
        return False

    return bool(
        re.fullmatch(
            r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+",
            email.strip()
        )
    )


def send_notification(order_id, status):
    """
    Send an event to the notify queue.
    Logic Apps retrieves customer details from Table Storage.
    """

    notification_message = {
        "order_id": order_id,
        "status": status
    }

    notification_queue_client.send_message(
        json.dumps(notification_message)
    )

    logging.info(
        "Notification event queued for order %s with status %s",
        order_id,
        status
    )


# --------------------------------------------------
# 1. HEALTH CHECK
# GET /api/health
# --------------------------------------------------

@app.route(
    route="health",
    methods=["GET"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def health_check(req: func.HttpRequest) -> func.HttpResponse:

    return func.HttpResponse(
        json.dumps({
            "status": "healthy",
            "message": "Campus Cafe API is running"
        }),
        status_code=200,
        mimetype="application/json"
    )


# --------------------------------------------------
# 2. CREATE ORDER
# POST /api/orders
# --------------------------------------------------

@app.route(
    route="orders",
    methods=["POST"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def create_order(req: func.HttpRequest) -> func.HttpResponse:

    try:
        data = req.get_json()

        if not isinstance(data, dict):
            return func.HttpResponse(
                json.dumps({"error": "Invalid request data"}),
                status_code=400,
                mimetype="application/json"
            )

        customer_name = data.get("customer_name")

        if not isinstance(customer_name, str):
            return func.HttpResponse(
                json.dumps({"error": "Customer name is required"}),
                status_code=400,
                mimetype="application/json"
            )

        customer_name = customer_name.strip()

        if not customer_name or len(customer_name) > 100:
            return func.HttpResponse(
                json.dumps({"error": "Invalid customer name"}),
                status_code=400,
                mimetype="application/json"
            )

        customer_email = data.get("customer_email")

        if not valid_email(customer_email):
            return func.HttpResponse(
                json.dumps({"error": "A valid customer email is required"}),
                status_code=400,
                mimetype="application/json"
            )

        customer_email = customer_email.strip()

        items = data.get("items", [])

        if not isinstance(items, list) or not items:
            return func.HttpResponse(
                json.dumps({"error": "Your cart is empty or invalid"}),
                status_code=400,
                mimetype="application/json"
            )

        total = 0

        for item in items:

            if not isinstance(item, dict):
                return func.HttpResponse(
                    json.dumps({"error": "Invalid item data"}),
                    status_code=400,
                    mimetype="application/json"
                )

            name = item.get("name")

            if not isinstance(name, str) or not name.strip():
                return func.HttpResponse(
                    json.dumps({"error": "Product name is required"}),
                    status_code=400,
                    mimetype="application/json"
                )

            raw_price = item.get("price", 0)
            raw_quantity = item.get("quantity", 1)

            if isinstance(raw_price, bool):
                return func.HttpResponse(
                    json.dumps({"error": "Invalid item price"}),
                    status_code=400,
                    mimetype="application/json"
                )

            if isinstance(raw_quantity, bool):
                return func.HttpResponse(
                    json.dumps({"error": "Invalid item quantity"}),
                    status_code=400,
                    mimetype="application/json"
                )

            price = float(raw_price)

            if not math.isfinite(price) or price <= 0:
                return func.HttpResponse(
                    json.dumps({"error": "Invalid item price"}),
                    status_code=400,
                    mimetype="application/json"
                )

            if isinstance(raw_quantity, float):
                if (
                    not math.isfinite(raw_quantity)
                    or not raw_quantity.is_integer()
                ):
                    return func.HttpResponse(
                        json.dumps({"error": "Invalid item quantity"}),
                        status_code=400,
                        mimetype="application/json"
                    )

            quantity = int(raw_quantity)

            if quantity <= 0:
                return func.HttpResponse(
                    json.dumps({"error": "Invalid item quantity"}),
                    status_code=400,
                    mimetype="application/json"
                )

            total += price * quantity

        order_id = str(uuid.uuid4())[:8].upper()
        created_at = datetime.now(timezone.utc).isoformat()

        order = {
            "PartitionKey": "CampusCafe",
            "RowKey": order_id,
            "customer_name": customer_name,
            "customer_email": customer_email,
            "items": json.dumps(items),
            "total": total,
            "status": "Received",
            "created_at": created_at
        }

        table_client.create_entity(entity=order)

        queue_message = {
            "order_id": order_id,
            "items": items,
            "total": total
        }

        queue_client.send_message(json.dumps(queue_message))

        send_notification(
            order_id=order_id,
            status="Received"
        )

        logging.info("Order %s created successfully", order_id)

        return func.HttpResponse(
            json.dumps({
                "message": "Order placed successfully",
                "order_id": order_id,
                "total": total,
                "status": "Received"
            }),
            status_code=201,
            mimetype="application/json"
        )

    except (ValueError, TypeError, OverflowError):
        return func.HttpResponse(
            json.dumps({"error": "Invalid request data"}),
            status_code=400,
            mimetype="application/json"
        )

    except Exception:
        logging.exception("Failed to create order")

        return func.HttpResponse(
            json.dumps({"error": "Unable to create order"}),
            status_code=500,
            mimetype="application/json"
        )


# --------------------------------------------------
# 3. GET ORDER STATUS
# GET /api/orders/{order_id}
# --------------------------------------------------

@app.route(
    route="orders/{order_id}",
    methods=["GET"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def get_order_status(req: func.HttpRequest) -> func.HttpResponse:

    order_id = req.route_params.get("order_id")

    try:
        entity = table_client.get_entity(
            partition_key="CampusCafe",
            row_key=order_id
        )

        return func.HttpResponse(
            json.dumps(format_order(entity)),
            status_code=200,
            mimetype="application/json"
        )

    except Exception:
        logging.exception("Order lookup failed: %s", order_id)

        return func.HttpResponse(
            json.dumps({"error": "Order not found"}),
            status_code=404,
            mimetype="application/json"
        )


# --------------------------------------------------
# 4. UPDATE ORDER STATUS
# POST /api/orders/{order_id}/status
# FUNCTION KEY + ENTRA STAFF ROLE REQUIRED
# --------------------------------------------------

@app.route(
    route="orders/{order_id}/status",
    methods=["POST"],
    auth_level=func.AuthLevel.FUNCTION
)
def update_order_status(req: func.HttpRequest) -> func.HttpResponse:

    order_id = req.route_params.get("order_id")

    # Check staff role before processing the request.
    if not has_staff_role(req):
        return func.HttpResponse(
            json.dumps({
                "error": "Access denied. Campus Cafe Staff role required."
            }),
            status_code=403,
            mimetype="application/json"
        )

    try:
        data = req.get_json()

        if not isinstance(data, dict):
            return func.HttpResponse(
                json.dumps({"error": "Invalid request data"}),
                status_code=400,
                mimetype="application/json"
            )

        new_status = data.get("status")

        if not isinstance(new_status, str):
            return func.HttpResponse(
                json.dumps({"error": "Invalid order status"}),
                status_code=400,
                mimetype="application/json"
            )

        entity = table_client.get_entity(
            partition_key="CampusCafe",
            row_key=order_id
        )

        current_status = entity.get("status", "Received")

        allowed_transitions = {
            "Received": ["Preparing", "Cancelled"],
            "Preparing": ["Ready", "Cancelled"],
            "Ready": ["Completed", "Cancelled"],
            "Completed": [],
            "Cancelled": []
        }

        if new_status not in allowed_transitions.get(current_status, []):
            return func.HttpResponse(
                json.dumps({
                    "error": (
                        f"Cannot change order status from "
                        f"{current_status} to {new_status}"
                    )
                }),
                status_code=400,
                mimetype="application/json"
            )

        entity["status"] = new_status

        table_client.update_entity(
            entity=entity,
            mode=UpdateMode.MERGE
        )

        send_notification(
            order_id=order_id,
            status=new_status
        )

        logging.info(
            "Order %s successfully updated from %s to %s",
            order_id,
            current_status,
            new_status
        )

        return func.HttpResponse(
            json.dumps({
                "message": "Order status updated successfully",
                "order_id": order_id,
                "status": new_status
            }),
            status_code=200,
            mimetype="application/json"
        )

    except ValueError:
        return func.HttpResponse(
            json.dumps({"error": "Invalid JSON request"}),
            status_code=400,
            mimetype="application/json"
        )

    except Exception:
        logging.exception("Status update failed for order %s", order_id)

        return func.HttpResponse(
            json.dumps({"error": "Unable to update order status"}),
            status_code=500,
            mimetype="application/json"
        )


# --------------------------------------------------
# 5. GET ALL ORDERS
# GET /api/orders
# FUNCTION KEY + ENTRA STAFF ROLE REQUIRED
# --------------------------------------------------

@app.route(
    route="orders",
    methods=["GET"],
    auth_level=func.AuthLevel.FUNCTION
)
def get_all_orders(req: func.HttpRequest) -> func.HttpResponse:

    # Check staff role before retrieving orders.
    if not has_staff_role(req):
        return func.HttpResponse(
            json.dumps({
                "error": "Access denied. Campus Cafe Staff role required."
            }),
            status_code=403,
            mimetype="application/json"
        )

    try:
        entities = table_client.query_entities(
            query_filter="PartitionKey eq 'CampusCafe'"
        )

        orders = [
            format_order(entity)
            for entity in entities
        ]

        orders.sort(
            key=lambda order: order["created_at"],
            reverse=True
        )

        return func.HttpResponse(
            json.dumps(orders),
            status_code=200,
            mimetype="application/json"
        )

    except Exception:
        logging.exception("Failed to retrieve orders")

        return func.HttpResponse(
            json.dumps({"error": "Unable to retrieve orders"}),
            status_code=500,
            mimetype="application/json"
        )


# --------------------------------------------------
# 6. ORDER PROCESSING QUEUE TRIGGER
# --------------------------------------------------

@app.function_name(name="process_order_queue")
@app.queue_trigger(
    arg_name="message",
    queue_name="cafe-orders",
    connection="AzureWebJobsStorage"
)
def process_order_queue(message: func.QueueMessage):

    try:
        message_body = message.get_body()

        if not message_body:
            logging.warning(
                "Empty queue message received. Skipping message."
            )
            return

        try:
            order_data = json.loads(
                message_body.decode("utf-8")
            )
        except (UnicodeDecodeError, json.JSONDecodeError):
            logging.warning(
                "Invalid JSON queue message received. Skipping message."
            )
            return

        if not isinstance(order_data, dict):
            logging.warning(
                "Queue message is not a JSON object. Skipping message."
            )
            return

        order_id = order_data.get("order_id")
        items = order_data.get("items", [])
        total = order_data.get("total", 0)

        if not order_id:
            logging.warning(
                "Queue message has no order_id. Skipping message."
            )
            return

        logging.info("--------------------------------")
        logging.info("CAMPUS CAFE ORDER PROCESSING")
        logging.info("Order ID: %s", order_id)
        logging.info("Items: %s", items)
        logging.info("Total: $%s", total)
        logging.info("Order successfully processed")
        logging.info("--------------------------------")

    except Exception:
        logging.exception("Unexpected queue processing failure")
        raise


# --------------------------------------------------
# 7. AUTOMATED NIGHTLY ORDER BACKUP
# Runs every day at 03:00 UTC
# Canada Central + Canada East
# --------------------------------------------------

@app.function_name(name="nightly_order_backup")
@app.timer_trigger(
    schedule="0 0 3 * * *",
    arg_name="timer",
    run_on_startup=False,
    use_monitor=True
)
def nightly_order_backup(timer: func.TimerRequest):

    try:
        logging.info("Starting Campus Cafe nightly backup")

        # Retrieve all orders
        entities = table_client.query_entities(
            query_filter="PartitionKey eq 'CampusCafe'"
        )

        orders = [
            dict(entity)
            for entity in entities
        ]

        # Generate backup filename
        backup_time = datetime.now(timezone.utc)
        timestamp = backup_time.strftime("%Y-%m-%d-%H-%M-%S")

        backup_filename = f"orders-backup-{timestamp}.json"

        backup_data = json.dumps(
            orders,
            indent=2,
            default=str
        )

        # ------------------------------------------
        # PRIMARY BACKUP - CANADA CENTRAL
        # ------------------------------------------

        backup_container_client.upload_blob(
            name=backup_filename,
            data=backup_data,
            overwrite=False
        )

        logging.info(
            "Primary backup completed in Canada Central: %s",
            backup_filename
        )

        # ------------------------------------------
        # DISASTER RECOVERY BACKUP - CANADA EAST
        # ------------------------------------------

        dr_storage_account = os.environ.get(
            "DR_STORAGE_ACCOUNT_NAME"
        )

        if not dr_storage_account:
            raise ValueError(
                "DR_STORAGE_ACCOUNT_NAME is missing"
            )

        dr_blob_service = BlobServiceClient(
            account_url=(
                f"https://{dr_storage_account}.blob.core.windows.net"
            ),
            credential=credential
        )

        dr_container_client = dr_blob_service.get_container_client(
            "campuscafe-dr-backups"
        )

        dr_container_client.upload_blob(
            name=backup_filename,
            data=backup_data,
            overwrite=False
        )

        logging.info(
            "Disaster recovery backup completed in Canada East: %s",
            backup_filename
        )

        logging.info(
            "Campus Cafe backup completed successfully. "
            "Orders: %s. Backup file: %s",
            len(orders),
            backup_filename
        )

    except Exception:
        logging.exception(
            "Campus Cafe nightly backup failed"
        )
        raise


# --------------------------------------------------
# 8. AUTOMATED 30-DAY CUSTOMER DATA PURGE
# Runs every day at 04:00 UTC
# Removes customer name and email after 30 days.
# --------------------------------------------------

@app.function_name(name="purge_old_customer_data")
@app.timer_trigger(
    schedule="0 0 4 * * *",
    arg_name="timer",
    run_on_startup=False,
    use_monitor=True
)
def purge_old_customer_data(timer: func.TimerRequest):

    try:
        logging.info("Starting 30-day customer data purge")

        cutoff_date = datetime.now(timezone.utc) - timedelta(days=30)

        entities = table_client.query_entities(
            query_filter="PartitionKey eq 'CampusCafe'"
        )

        purged_count = 0
        skipped_count = 0

        for entity in entities:

            created_at = entity.get("created_at")

            if not created_at:
                logging.warning(
                    "Order %s has no creation date. Skipping.",
                    entity.get("RowKey", "Unknown")
                )
                skipped_count += 1
                continue

            try:
                order_date = datetime.fromisoformat(
                    created_at.replace("Z", "+00:00")
                )

                if order_date.tzinfo is None:
                    order_date = order_date.replace(
                        tzinfo=timezone.utc
                    )

            except (ValueError, TypeError, AttributeError):
                logging.warning(
                    "Invalid creation date for order %s. Skipping.",
                    entity.get("RowKey", "Unknown")
                )
                skipped_count += 1
                continue

            if order_date < cutoff_date:

                if (
                    "customer_email" not in entity
                    and "customer_name" not in entity
                ):
                    continue

                # Rebuild entity without customer information
                cleaned_entity = {
                    key: value
                    for key, value in entity.items()
                    if key not in ("customer_email", "customer_name")
                }

                # Replace entity with retained properties only
                table_client.update_entity(
                    entity=cleaned_entity,
                    mode=UpdateMode.REPLACE
                )

                purged_count += 1

                logging.info(
                    "Customer information permanently removed for order %s",
                    entity["RowKey"]
                )

        logging.info(
            "30-day purge completed. "
            "Records cleaned: %s. Records skipped: %s.",
            purged_count,
            skipped_count
        )

    except Exception:
        logging.exception("30-day customer data purge failed")
        raise
