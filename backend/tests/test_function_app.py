
import base64
import importlib
import json
import os
import sys
from unittest.mock import MagicMock, patch

import pytest


# --------------------------------------------------
# TEST SETUP - MOCK AZURE MANAGED IDENTITY STORAGE
# --------------------------------------------------

@pytest.fixture(scope="module")
def app_module():
    test_environment = {
        "AZURE_STORAGE_ACCOUNT_NAME": "teststorage",
        "DR_STORAGE_ACCOUNT_NAME": "testdrstorage"
    }

    with patch.dict(os.environ, test_environment):
        with patch(
            "azure.identity.DefaultAzureCredential"
        ) as credential_factory, patch(
            "azure.data.tables.TableServiceClient"
        ) as table_factory, patch(
            "azure.storage.queue.QueueServiceClient"
        ) as queue_factory, patch(
            "azure.storage.blob.BlobServiceClient"
        ) as blob_factory:

            # Mock managed identity
            credential_factory.return_value = MagicMock()

            # Mock Table Storage
            table_service = MagicMock()
            table_client = MagicMock()

            table_service.create_table_if_not_exists.return_value = table_client
            table_service.get_table_client.return_value = table_client
            table_factory.return_value = table_service

            # Mock Queue Storage
            queue_service = MagicMock()
            order_queue_client = MagicMock()
            notification_queue_client = MagicMock()

            def get_queue_client(queue_name):
                if queue_name == "cafe-orders":
                    return order_queue_client

                if queue_name == "notify":
                    return notification_queue_client

                raise ValueError(f"Unexpected queue name: {queue_name}")

            queue_service.get_queue_client.side_effect = get_queue_client
            queue_factory.return_value = queue_service

            # Mock Blob Storage
            blob_service = MagicMock()
            blob_factory.return_value = blob_service

            # Clear any previously imported module
            sys.modules.pop("function_app", None)

            module = importlib.import_module("function_app")

            yield module

            # Clean up after tests
            sys.modules.pop("function_app", None)


# --------------------------------------------------
# TEST DATA
# --------------------------------------------------

def valid_order_payload(items=None):
    return {
        "customer_name": "Test Customer",
        "customer_email": "customer@example.com",
        "items": items if items is not None else [
            {
                "name": "Coffee",
                "price": 5,
                "quantity": 1
            }
        ]
    }


# --------------------------------------------------
# AUTHENTICATION TEST HELPER
# --------------------------------------------------

def staff_auth_headers():
    principal = {
        "auth_typ": "aad",
        "role_typ": "roles",
        "claims": [
            {
                "typ": "roles",
                "val": "CampusCafe.Staff"
            }
        ]
    }

    return {
        "X-MS-CLIENT-PRINCIPAL": base64.b64encode(
            json.dumps(principal).encode("utf-8")
        ).decode("utf-8")
    }


# --------------------------------------------------
# HTTP REQUEST HELPER
# --------------------------------------------------

def make_request(
    module,
    method,
    url,
    body=b"",
    route_params=None,
    headers=None
):
    request_headers = headers or {}

    # Simulate an authorized staff member for status updates.
    if method == "POST" and url == "/api/orders/123/status":
        request_headers = staff_auth_headers()

    request = module.func.HttpRequest(
        method=method,
        url=url,
        headers=request_headers,
        params={},
        route_params=route_params or {},
        body=body
    )

    if method == "POST" and url == "/api/orders":
        return module.create_order(request)

    if method == "GET" and url == "/api/orders/123":
        return module.get_order_status(request)

    if method == "POST" and url == "/api/orders/123/status":
        return module.update_order_status(request)

    raise ValueError(f"Unsupported test request: {method} {url}")


# --------------------------------------------------
# CREATE ORDER TESTS
# --------------------------------------------------

def test_create_order_rejects_empty_cart(app_module):
    payload = valid_order_payload(items=[])

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_rejects_negative_price(app_module):
    payload = valid_order_payload([
        {"name": "Coffee", "price": -5, "quantity": 1}
    ])

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_rejects_zero_quantity(app_module):
    payload = valid_order_payload([
        {"name": "Coffee", "price": 5, "quantity": 0}
    ])

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_accepts_valid_order(app_module):
    payload = valid_order_payload()

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 201


def test_create_order_rejects_zero_price(app_module):
    payload = valid_order_payload([
        {"name": "Coffee", "price": 0, "quantity": 1}
    ])

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_rejects_invalid_json(app_module):
    response = make_request(
        app_module, "POST", "/api/orders", b"invalid json"
    )

    assert response.status_code == 400


def test_create_order_rejects_missing_item_name(app_module):
    payload = valid_order_payload([
        {"price": 5, "quantity": 1}
    ])

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_rejects_invalid_price_type(app_module):
    payload = valid_order_payload([
        {"name": "Coffee", "price": "hello", "quantity": 1}
    ])

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_rejects_invalid_quantity_type(app_module):
    payload = valid_order_payload([
        {"name": "Coffee", "price": 5, "quantity": "abc"}
    ])

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_rejects_invalid_item_structure(app_module):
    payload = valid_order_payload(["Coffee"])

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


# --------------------------------------------------
# CUSTOMER DETAILS TESTS
# --------------------------------------------------

def test_create_order_rejects_missing_customer_name(app_module):
    payload = valid_order_payload()
    del payload["customer_name"]

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_rejects_empty_customer_name(app_module):
    payload = valid_order_payload()
    payload["customer_name"] = "   "

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_rejects_customer_name_over_100_characters(app_module):
    payload = valid_order_payload()
    payload["customer_name"] = "A" * 101

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_rejects_missing_customer_email(app_module):
    payload = valid_order_payload()
    del payload["customer_email"]

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


@pytest.mark.parametrize(
    "email",
    [
        "invalid-email",
        "missing-at-symbol.com",
        "missing-domain@",
        "@missing-name.com",
        "customer@example",
        "customer example@example.com"
    ]
)
def test_create_order_rejects_invalid_customer_email(app_module, email):
    payload = valid_order_payload()
    payload["customer_email"] = email

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_saves_customer_details(app_module):
    payload = valid_order_payload()

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 201

    saved_order = app_module.table_client.create_entity.call_args.kwargs[
        "entity"
    ]

    assert saved_order["customer_name"] == "Test Customer"
    assert saved_order["customer_email"] == "customer@example.com"


# --------------------------------------------------
# NOTIFICATION QUEUE TESTS
# --------------------------------------------------

def test_create_order_sends_order_to_existing_queue(app_module):
    app_module.queue_client.send_message.reset_mock()

    payload = valid_order_payload()

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 201
    app_module.queue_client.send_message.assert_called_once()


def test_create_order_sends_received_notification(app_module):
    app_module.notification_queue_client.send_message.reset_mock()

    payload = valid_order_payload()

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 201

    app_module.notification_queue_client.send_message.assert_called_once()

    message = json.loads(
        app_module.notification_queue_client.send_message.call_args.args[0]
    )

    assert message["status"] == "Received"
    assert "order_id" in message
    assert "customer_email" not in message
    assert "customer_name" not in message


# --------------------------------------------------
# ORDER STATUS TESTS
# --------------------------------------------------

def test_update_order_rejects_unauthorized_request(app_module):
    request = app_module.func.HttpRequest(
        method="POST",
        url="/api/orders/123/status",
        headers={},
        params={},
        route_params={"order_id": "123"},
        body=json.dumps({"status": "Preparing"}).encode()
    )

    response = app_module.update_order_status(request)

    assert response.status_code == 403


def test_update_order_rejects_invalid_status(app_module):
    payload = {"status": "Flying"}

    response = make_request(
        app_module,
        "POST",
        "/api/orders/123/status",
        json.dumps(payload).encode(),
        route_params={"order_id": "123"}
    )

    assert response.status_code == 400


def test_get_order_status_returns_404_for_missing_order(app_module):
    app_module.table_client.get_entity.side_effect = Exception("Not found")

    response = make_request(
        app_module,
        "GET",
        "/api/orders/123",
        route_params={"order_id": "123"}
    )

    assert response.status_code == 404

    app_module.table_client.get_entity.side_effect = None


def test_update_order_rejects_skipping_to_completed(app_module):
    app_module.table_client.get_entity.return_value = {
        "PartitionKey": "CampusCafe",
        "RowKey": "123",
        "status": "Received"
    }

    payload = {"status": "Completed"}

    response = make_request(
        app_module,
        "POST",
        "/api/orders/123/status",
        json.dumps(payload).encode(),
        route_params={"order_id": "123"}
    )

    assert response.status_code == 400


def test_update_order_allows_received_to_preparing(app_module):
    app_module.table_client.update_entity.reset_mock()
    app_module.notification_queue_client.send_message.reset_mock()

    app_module.table_client.get_entity.return_value = {
        "PartitionKey": "CampusCafe",
        "RowKey": "123",
        "status": "Received"
    }

    payload = {"status": "Preparing"}

    response = make_request(
        app_module,
        "POST",
        "/api/orders/123/status",
        json.dumps(payload).encode(),
        route_params={"order_id": "123"}
    )

    assert response.status_code == 200
    app_module.table_client.update_entity.assert_called_once()
    app_module.notification_queue_client.send_message.assert_called_once()


def test_update_order_allows_preparing_to_ready(app_module):
    app_module.table_client.update_entity.reset_mock()

    app_module.table_client.get_entity.return_value = {
        "PartitionKey": "CampusCafe",
        "RowKey": "123",
        "status": "Preparing"
    }

    payload = {"status": "Ready"}

    response = make_request(
        app_module,
        "POST",
        "/api/orders/123/status",
        json.dumps(payload).encode(),
        route_params={"order_id": "123"}
    )

    assert response.status_code == 200
    app_module.table_client.update_entity.assert_called_once()


def test_update_order_allows_ready_to_completed(app_module):
    app_module.table_client.update_entity.reset_mock()

    app_module.table_client.get_entity.return_value = {
        "PartitionKey": "CampusCafe",
        "RowKey": "123",
        "status": "Ready"
    }

    payload = {"status": "Completed"}

    response = make_request(
        app_module,
        "POST",
        "/api/orders/123/status",
        json.dumps(payload).encode(),
        route_params={"order_id": "123"}
    )

    assert response.status_code == 200
    app_module.table_client.update_entity.assert_called_once()


def test_update_order_rejects_completed_to_preparing(app_module):
    app_module.table_client.update_entity.reset_mock()

    app_module.table_client.get_entity.return_value = {
        "PartitionKey": "CampusCafe",
        "RowKey": "123",
        "status": "Completed"
    }

    payload = {"status": "Preparing"}

    response = make_request(
        app_module,
        "POST",
        "/api/orders/123/status",
        json.dumps(payload).encode(),
        route_params={"order_id": "123"}
    )

    assert response.status_code == 400
    app_module.table_client.update_entity.assert_not_called()


def test_update_order_allows_received_to_cancelled(app_module):
    app_module.table_client.update_entity.reset_mock()

    app_module.table_client.get_entity.return_value = {
        "PartitionKey": "CampusCafe",
        "RowKey": "123",
        "status": "Received"
    }

    payload = {"status": "Cancelled"}

    response = make_request(
        app_module,
        "POST",
        "/api/orders/123/status",
        json.dumps(payload).encode(),
        route_params={"order_id": "123"}
    )

    assert response.status_code == 200
    app_module.table_client.update_entity.assert_called_once()


def test_status_change_notification_contains_order_id_and_status(app_module):
    app_module.notification_queue_client.send_message.reset_mock()

    app_module.table_client.get_entity.return_value = {
        "PartitionKey": "CampusCafe",
        "RowKey": "123",
        "status": "Preparing"
    }

    payload = {"status": "Ready"}

    response = make_request(
        app_module,
        "POST",
        "/api/orders/123/status",
        json.dumps(payload).encode(),
        route_params={"order_id": "123"}
    )

    assert response.status_code == 200

    message = json.loads(
        app_module.notification_queue_client.send_message.call_args.args[0]
    )

    assert message == {
        "order_id": "123",
        "status": "Ready"
    }


def test_invalid_status_does_not_send_notification(app_module):
    app_module.notification_queue_client.send_message.reset_mock()

    app_module.table_client.get_entity.return_value = {
        "PartitionKey": "CampusCafe",
        "RowKey": "123",
        "status": "Received"
    }

    payload = {"status": "Completed"}

    response = make_request(
        app_module,
        "POST",
        "/api/orders/123/status",
        json.dumps(payload).encode(),
        route_params={"order_id": "123"}
    )

    assert response.status_code == 400
    app_module.notification_queue_client.send_message.assert_not_called()


# --------------------------------------------------
# ADDITIONAL INPUT VALIDATION TESTS
# --------------------------------------------------

def test_create_order_rejects_negative_quantity(app_module):
    payload = valid_order_payload([
        {"name": "Coffee", "price": 5, "quantity": -1}
    ])

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_rejects_decimal_quantity(app_module):
    payload = valid_order_payload([
        {"name": "Coffee", "price": 5, "quantity": 1.5}
    ])

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_rejects_nan_price(app_module):
    payload = valid_order_payload([
        {"name": "Coffee", "price": float("nan"), "quantity": 1}
    ])

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_rejects_infinite_price(app_module):
    payload = valid_order_payload([
        {"name": "Coffee", "price": float("inf"), "quantity": 1}
    ])

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_create_order_rejects_boolean_price(app_module):
    payload = valid_order_payload([
        {"name": "Coffee", "price": True, "quantity": 1}
    ])

    response = make_request(
        app_module, "POST", "/api/orders",
        json.dumps(payload).encode()
    )

    assert response.status_code == 400


def test_purge_old_customer_data_removes_customer_fields_from_old_orders(app_module):
    table_client = app_module.table_client

    old_order = {
        "PartitionKey": "CampusCafe",
        "RowKey": "PURGE-TEST-OLD",
        "created_at": "2020-01-01T00:00:00+00:00",
        "customer_name": "Old Test Customer",
        "customer_email": "old-test@example.com",
        "status": "Completed",
        "total": 3.0
    }

    recent_order = {
        "PartitionKey": "CampusCafe",
        "RowKey": "PURGE-TEST-RECENT",
        "created_at": "2099-01-01T00:00:00+00:00",
        "customer_name": "Recent Test Customer",
        "customer_email": "recent-test@example.com",
        "status": "Received",
        "total": 3.0
    }

    table_client.query_entities.return_value = [old_order, recent_order]
    table_client.update_entity.reset_mock()

    app_module.purge_old_customer_data(MagicMock())

    table_client.update_entity.assert_called_once()

    cleaned = table_client.update_entity.call_args.kwargs["entity"]

    assert cleaned["RowKey"] == "PURGE-TEST-OLD"
    assert "customer_name" not in cleaned
    assert "customer_email" not in cleaned
    assert cleaned["status"] == "Completed"
    assert cleaned["total"] == 3.0
    assert table_client.update_entity.call_args.kwargs["mode"] == app_module.UpdateMode.REPLACE


# --------------------------------------------------
# CUSTOMER EMAIL TESTS
# --------------------------------------------------

def make_queue_message(module, body):
    return module.func.QueueMessage(body=json.dumps(body).encode("utf-8"))


def stored_order(email="customer@example.com"):
    entity = {
        "PartitionKey": "CampusCafe",
        "RowKey": "ABC12345",
        "customer_name": "Test <Customer>",
        "items": json.dumps([{"name": "Coffee", "price": 5, "quantity": 2}]),
        "total": 10.0,
        "status": "Received"
    }
    if email:
        entity["customer_email"] = email
    return entity


def test_send_order_email_sends_to_customer(app_module):
    email_client = MagicMock()
    app_module.table_client.get_entity.return_value = stored_order()
    app_module.table_client.get_entity.side_effect = None

    with patch.dict(os.environ, {"EMAIL_SENDER_ADDRESS": "DoNotReply@test.azurecomm.net"}), \
            patch.object(app_module, "get_email_client", return_value=email_client):
        app_module.send_order_email(
            make_queue_message(app_module, {"order_id": "ABC12345", "status": "Received"})
        )

    email_client.begin_send.assert_called_once()
    sent = email_client.begin_send.call_args.args[0]
    assert sent["recipients"]["to"][0]["address"] == "customer@example.com"
    assert sent["senderAddress"] == "DoNotReply@test.azurecomm.net"
    assert "ABC12345" in sent["content"]["subject"]
    assert "Test &lt;Customer&gt;" in sent["content"]["html"]
    assert "Coffee x 2" in sent["content"]["plainText"]


def test_send_order_email_skips_purged_customer(app_module):
    email_client = MagicMock()
    app_module.table_client.get_entity.return_value = stored_order(email=None)
    app_module.table_client.get_entity.side_effect = None

    with patch.dict(os.environ, {"EMAIL_SENDER_ADDRESS": "x@test.azurecomm.net"}), \
            patch.object(app_module, "get_email_client", return_value=email_client):
        app_module.send_order_email(
            make_queue_message(app_module, {"order_id": "ABC12345", "status": "Ready"})
        )

    email_client.begin_send.assert_not_called()


def test_send_order_email_fails_loudly_without_sender(app_module):
    app_module.table_client.get_entity.return_value = stored_order()
    app_module.table_client.get_entity.side_effect = None

    env = {k: v for k, v in os.environ.items() if k != "EMAIL_SENDER_ADDRESS"}
    with patch.dict(os.environ, env, clear=True):
        with pytest.raises(RuntimeError):
            app_module.send_order_email(
                make_queue_message(app_module, {"order_id": "ABC12345", "status": "Received"})
            )


def test_create_order_succeeds_when_notification_queue_fails(app_module):
    app_module.notification_queue_client.send_message.side_effect = Exception("queue down")
    try:
        response = make_request(
            app_module, "POST", "/api/orders",
            json.dumps(valid_order_payload()).encode()
        )
        assert response.status_code == 201
    finally:
        app_module.notification_queue_client.send_message.side_effect = None


def test_send_order_email_also_notifies_staff_on_new_order(app_module):
    email_client = MagicMock()
    app_module.table_client.get_entity.return_value = stored_order()
    app_module.table_client.get_entity.side_effect = None

    env = {
        "EMAIL_SENDER_ADDRESS": "DoNotReply@test.azurecomm.net",
        "STAFF_NOTIFICATION_EMAIL": "owner@example.com"
    }
    with patch.dict(os.environ, env), \
            patch.object(app_module, "get_email_client", return_value=email_client):
        app_module.send_order_email(
            make_queue_message(app_module, {"order_id": "ABC12345", "status": "Received"})
        )

    recipients = [
        call.args[0]["recipients"]["to"][0]["address"]
        for call in email_client.begin_send.call_args_list
    ]
    assert recipients == ["customer@example.com", "owner@example.com"]
    staff_message = email_client.begin_send.call_args_list[1].args[0]
    assert "New Campus Cafe order #ABC12345" in staff_message["content"]["subject"]
    assert "customer@example.com" in staff_message["content"]["plainText"]


def test_staff_not_emailed_on_status_changes(app_module):
    email_client = MagicMock()
    app_module.table_client.get_entity.return_value = stored_order()
    app_module.table_client.get_entity.side_effect = None

    env = {
        "EMAIL_SENDER_ADDRESS": "DoNotReply@test.azurecomm.net",
        "STAFF_NOTIFICATION_EMAIL": "owner@example.com"
    }
    with patch.dict(os.environ, env), \
            patch.object(app_module, "get_email_client", return_value=email_client):
        app_module.send_order_email(
            make_queue_message(app_module, {"order_id": "ABC12345", "status": "Ready"})
        )

    assert email_client.begin_send.call_count == 1
