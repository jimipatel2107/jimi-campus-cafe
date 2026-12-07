
import azure.functions as func
import json
import uuid
import os
import datetime
from azure.data.tables import TableServiceClient

app = func.FunctionApp()

# Connect to local Azure Table Storage
connection_string = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")

table_service = TableServiceClient.from_connection_string(
    conn_str=connection_string
)

# Create the CafeOrders table if it does not exist
table_client = table_service.create_table_if_not_exists(
    table_name="CafeOrders"
)


# API 1: Check whether the backend is running
@app.route(
    route="health",
    methods=["GET"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def health_check(req: func.HttpRequest) -> func.HttpResponse:

    response = {
        "status": "success",
        "message": "Campus Cafe API is running!"
    }

    return func.HttpResponse(
        json.dumps(response),
        mimetype="application/json",
        status_code=200
    )


# API 2: Receive a customer order
@app.route(
    route="orders",
    methods=["POST"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def create_order(req: func.HttpRequest) -> func.HttpResponse:

    try:
        data = req.get_json()
        items = data.get("items")

        if not isinstance(items, list) or not items:
            raise ValueError("Order must contain at least one item.")

        total = 0

        for item in items:
            if not isinstance(item, dict):
                raise ValueError("Invalid order item.")

            name = item.get("name")
            price = item.get("price")

            if not isinstance(name, str) or not name.strip():
                raise ValueError("Each item needs a name.")

            if isinstance(price, bool) or not isinstance(price, (int, float)) or price <= 0:
                raise ValueError("Each item needs a valid price.")

            total += price

        order_id = str(uuid.uuid4())[:8].upper()

        # Prepare the order for Azure Table Storage
        order_entity = {
            "PartitionKey": "CampusCafe",
            "RowKey": order_id,
            "order_id": order_id,
            "items": json.dumps(items),
            "total": round(total, 2),
            "status": "Received",
            "created_at": datetime.datetime.now(
                datetime.timezone.utc
            ).isoformat()
        }

        # Save the order in the database
        table_client.create_entity(entity=order_entity)

        response = {
            "status": "success",
            "message": "Your order has been received!",
            "order_id": order_id,
            "total": round(total, 2),
            "items": items
        }

        return func.HttpResponse(
            json.dumps(response),
            mimetype="application/json",
            status_code=201
        )

    except (ValueError, TypeError):
        return func.HttpResponse(
            json.dumps({
                "status": "error",
                "message": "Invalid order. Please check your order details."
            }),
            mimetype="application/json",
            status_code=400
        )
# API 3: Check the status of an order
@app.route(
    route="orders/{order_id}",
    methods=["GET"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def get_order_status(req: func.HttpRequest) -> func.HttpResponse:

    order_id = req.route_params.get("order_id")

    try:
        order = table_client.get_entity(
            partition_key="CampusCafe",
            row_key=order_id
        )

        response = {
            "status": "success",
            "order_id": order["order_id"],
            "items": json.loads(order["items"]),
            "total": order["total"],
            "order_status": order["status"]
        }

        return func.HttpResponse(
            json.dumps(response),
            mimetype="application/json",
            status_code=200
        )

    except Exception:
        return func.HttpResponse(
            json.dumps({
                "status": "error",
                "message": "Order not found."
            }),
            mimetype="application/json",
            status_code=404
        )
    
# API 4: Update the status of an order
@app.route(
    route="orders/{order_id}/status",
    methods=["POST"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def update_order_status(req: func.HttpRequest) -> func.HttpResponse:

    try:
        order_id = req.route_params.get("order_id")

        data = req.get_json()
        new_status = data.get("status")

        # Allowed order statuses
        allowed_statuses = [
            "Received",
            "Preparing",
            "Ready",
            "Completed"
        ]

        if new_status not in allowed_statuses:
            return func.HttpResponse(
                json.dumps({
                    "status": "error",
                    "message": "Invalid order status."
                }),
                mimetype="application/json",
                status_code=400
            )

        # Find the existing order
        order = table_client.get_entity(
            partition_key="CampusCafe",
            row_key=order_id
        )

        # Update its status
        order["status"] = new_status

        table_client.update_entity(entity=order)

        return func.HttpResponse(
            json.dumps({
                "status": "success",
                "message": "Order status updated successfully.",
                "order_id": order_id,
                "order_status": new_status
            }),
            mimetype="application/json",
            status_code=200
        )

    except Exception:
        return func.HttpResponse(
            json.dumps({
                "status": "error",
                "message": "Unable to update order status."
            }),
            mimetype="application/json",
            status_code=404
        )

# API 5: Get all customer orders
@app.route(
    route="orders",
    methods=["GET"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def get_all_orders(req: func.HttpRequest) -> func.HttpResponse:

    try:
        orders = []

        # Retrieve all orders from Azure Table Storage
        for entity in table_client.list_entities():

            order = {
                "order_id": entity["order_id"],
                "items": json.loads(entity["items"]),
                "total": entity["total"],
                "status": entity["status"],
                "created_at": entity["created_at"]
            }

            orders.append(order)

        return func.HttpResponse(
            json.dumps({
                "status": "success",
                "total_orders": len(orders),
                "orders": orders
            }),
            mimetype="application/json",
            status_code=200
        )

    except Exception as error:

        return func.HttpResponse(
            json.dumps({
                "status": "error",
                "message": "Unable to retrieve orders."
            }),
            mimetype="application/json",
            status_code=500
        )




