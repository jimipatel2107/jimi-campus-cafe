
import azure.functions as func
import json
import uuid
import os
import logging

from datetime import datetime, timezone
from azure.data.tables import TableServiceClient, UpdateMode
from azure.storage.queue import QueueServiceClient


app = func.FunctionApp()


# --------------------------------------------------
# AZURE STORAGE CONNECTION
# --------------------------------------------------

connection_string = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")

if not connection_string:
    raise ValueError("AZURE_STORAGE_CONNECTION_STRING is missing")


# --------------------------------------------------
# AZURE TABLE STORAGE
# --------------------------------------------------

table_service = TableServiceClient.from_connection_string(
    connection_string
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

queue_service = QueueServiceClient.from_connection_string(
    connection_string
)

queue_client = queue_service.get_queue_client(
    "cafe-orders"
)

# Do not create the queue here.
# It already exists in Azurite.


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
        items = data.get("items", [])

        if not items:
            return func.HttpResponse(
                json.dumps({
                    "error": "Your cart is empty"
                }),
                status_code=400,
                mimetype="application/json"
            )

        total = 0

        for item in items:

            price = float(item.get("price", 0))
            quantity = int(item.get("quantity", 1))

            if price < 0 or quantity <= 0:
                return func.HttpResponse(
                    json.dumps({
                        "error": "Invalid item price or quantity"
                    }),
                    status_code=400,
                    mimetype="application/json"
                )

            total += price * quantity

        order_id = str(uuid.uuid4())[:8].upper()

        created_at = datetime.now(timezone.utc).isoformat()

        order = {
            "PartitionKey": "CampusCafe",
            "RowKey": order_id,
            "items": json.dumps(items),
            "total": total,
            "status": "Received",
            "created_at": created_at
        }

        # Save order in Table Storage
        table_client.create_entity(entity=order)

        # Send order to Queue Storage
        queue_message = {
            "order_id": order_id,
            "items": items,
            "total": total
        }

        queue_client.send_message(
            json.dumps(queue_message)
        )

        logging.info(
            "Order %s created successfully",
            order_id
        )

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

    except ValueError:
        return func.HttpResponse(
            json.dumps({
                "error": "Invalid request data"
            }),
            status_code=400,
            mimetype="application/json"
        )

    except Exception:
        logging.exception("Failed to create order")

        return func.HttpResponse(
            json.dumps({
                "error": "Unable to create order"
            }),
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

        logging.exception(
            "Order lookup failed: %s",
            order_id
        )

        return func.HttpResponse(
            json.dumps({
                "error": "Order not found"
            }),
            status_code=404,
            mimetype="application/json"
        )


# --------------------------------------------------
# 4. UPDATE ORDER STATUS
# POST /api/orders/{order_id}/status
# --------------------------------------------------

@app.route(
    route="orders/{order_id}/status",
    methods=["POST"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def update_order_status(req: func.HttpRequest) -> func.HttpResponse:

    order_id = req.route_params.get("order_id")

    try:

        data = req.get_json()
        new_status = data.get("status")

        allowed_statuses = [
            "Received",
            "Preparing",
            "Ready",
            "Completed",
            "Cancelled"
        ]

        if new_status not in allowed_statuses:

            return func.HttpResponse(
                json.dumps({
                    "error": "Invalid order status"
                }),
                status_code=400,
                mimetype="application/json"
            )

        # Retrieve existing order
        entity = table_client.get_entity(
            partition_key="CampusCafe",
            row_key=order_id
        )

        # Update status
        entity["status"] = new_status

        # Save changes using Azure Table UpdateMode
        table_client.update_entity(
            entity=entity,
            mode=UpdateMode.MERGE
        )

        logging.info(
            "Order %s successfully updated to %s",
            order_id,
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

    except Exception:

        logging.exception(
            "Status update failed for order %s",
            order_id
        )

        return func.HttpResponse(
            json.dumps({
                "error": "Unable to update order status"
            }),
            status_code=500,
            mimetype="application/json"
        )


# --------------------------------------------------
# 5. GET ALL ORDERS
# GET /api/orders
# --------------------------------------------------

@app.route(
    route="orders",
    methods=["GET"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def get_all_orders(req: func.HttpRequest) -> func.HttpResponse:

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
            json.dumps({
                "error": "Unable to retrieve orders"
            }),
            status_code=500,
            mimetype="application/json"
        )


# --------------------------------------------------
# 6. QUEUE TRIGGER
# Automatically processes new orders
# --------------------------------------------------

@app.function_name(name="process_order_queue")
@app.queue_trigger(
    arg_name="message",
    queue_name="cafe-orders",
    connection="AZURE_STORAGE_CONNECTION_STRING"
)
def process_order_queue(message: func.QueueMessage):

    try:

        order_data = json.loads(
            message.get_body().decode("utf-8")
        )

        order_id = order_data.get("order_id")
        items = order_data.get("items", [])
        total = order_data.get("total", 0)

        logging.info("--------------------------------")
        logging.info("CAMPUS CAFE ORDER PROCESSING")
        logging.info("Order ID: %s", order_id)
        logging.info("Items: %s", items)
        logging.info("Total: $%s", total)
        logging.info("Order successfully processed")
        logging.info("--------------------------------")

    except Exception:

        logging.exception("Queue processing failed")
        raise
