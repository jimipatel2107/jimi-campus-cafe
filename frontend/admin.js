
const API_BASE_URL =
    "https://campuscafe-api-2107-cqatb2erb9eph3hq.canadacentral-01.azurewebsites.net/api";

let isUpdating = false;
let adminFunctionKey = null;

function getAdminFunctionKey() {
    if (adminFunctionKey) {
        return adminFunctionKey;
    }

    const enteredKey = prompt("Enter the Campus Cafe admin Function key:");

    if (!enteredKey || !enteredKey.trim()) {
        throw new Error("Admin Function key is required.");
    }

    adminFunctionKey = enteredKey.trim();
    return adminFunctionKey;
}

async function apiRequest(url, options = {}) {
    const functionKey = getAdminFunctionKey();

    const response = await fetch(url, {
        ...options,
        credentials: "include",
        headers: {
            ...(options.headers || {}),
            "x-functions-key": functionKey
        }
    });

    const responseText = await response.text();

    let result = {};
    try {
        result = responseText ? JSON.parse(responseText) : {};
    } catch {
        result = { error: responseText };
    }

    if (response.status === 401 || response.status === 403) {
        adminFunctionKey = null;
        throw new Error(
            "Authentication failed. Check the Function key and Microsoft staff access."
        );
    }

    if (!response.ok) {
        throw new Error(result.error || "The API request failed.");
    }

    return result;
}

async function loadOrders() {
    if (isUpdating) return;

    const tableBody = document.getElementById("orders-table-body");
    const adminMessage = document.getElementById("admin-message");

    adminMessage.textContent = "Loading orders...";

    try {
        const orders = await apiRequest(`${API_BASE_URL}/orders`);

        tableBody.replaceChildren();

        if (!Array.isArray(orders) || orders.length === 0) {
            const row = document.createElement("tr");
            const cell = document.createElement("td");
            cell.colSpan = 6;
            cell.textContent = "No orders found.";
            row.appendChild(cell);
            tableBody.appendChild(row);

            adminMessage.textContent = "No customer orders available.";
            return;
        }

        orders.forEach(function(order) {
            const row = document.createElement("tr");
            row.id = "order-" + order.order_id;

            const itemNames = (order.items || [])
                .map(item => `${item.name} (x${item.quantity || 1})`)
                .join(", ");

            const values = [
                order.order_id,
                itemNames,
                "$" + Number(order.total).toFixed(2)
            ];

            values.forEach(value => {
                const cell = document.createElement("td");
                cell.textContent = value;
                row.appendChild(cell);
            });

            const statusCell = document.createElement("td");
            statusCell.id = "current-status-" + order.order_id;
            statusCell.textContent = order.status;
            row.appendChild(statusCell);

            const actionCell = document.createElement("td");
            const dropdown = document.createElement("select");
            dropdown.id = "status-" + order.order_id;

            [
                "Received",
                "Preparing",
                "Ready",
                "Completed",
                "Cancelled"
            ].forEach(status => {
                const option = document.createElement("option");
                option.value = status;
                option.textContent = status;
                dropdown.appendChild(option);
            });

            dropdown.value = order.status;

            const updateButton = document.createElement("button");
            updateButton.textContent = "Update";
            updateButton.addEventListener("click", function() {
                updateOrderStatus(order.order_id);
            });

            actionCell.append(dropdown, updateButton);
            row.appendChild(actionCell);

            const dateCell = document.createElement("td");
            dateCell.textContent = order.created_at
                ? new Date(order.created_at).toLocaleString()
                : "Not available";
            row.appendChild(dateCell);

            tableBody.appendChild(row);
        });

        adminMessage.textContent =
            "Successfully loaded " + orders.length + " orders.";

    } catch (error) {
        adminMessage.textContent =
            "Unable to load orders. " + error.message;
        console.error("Load Orders Error:", error);
    }
}

async function updateOrderStatus(orderId) {
    if (isUpdating) return;

    isUpdating = true;

    const dropdown = document.getElementById("status-" + orderId);
    const button = dropdown.nextElementSibling;
    const adminMessage = document.getElementById("admin-message");
    const selectedStatus = dropdown.value;

    button.disabled = true;
    dropdown.disabled = true;
    adminMessage.textContent = "Updating order status...";

    try {
        const result = await apiRequest(
            `${API_BASE_URL}/orders/${encodeURIComponent(orderId)}/status`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({ status: selectedStatus })
            }
        );

        document.getElementById(
            "current-status-" + orderId
        ).textContent = result.status;

        adminMessage.textContent =
            "Order " + orderId +
            " successfully updated to " + result.status + ".";

    } catch (error) {
        adminMessage.textContent =
            "Unable to update order status. " + error.message;
        console.error("Status Update Error:", error);

    } finally {
        button.disabled = false;
        dropdown.disabled = false;
        isUpdating = false;
    }
}
