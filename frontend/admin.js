
const API_BASE_URL = "https://campuscafe-api-2107-cqatb2erb9eph3hq.canadacentral-01.azurewebsites.net/api";

let isUpdating = false;
let adminFunctionKey = null;


// Ask for the Function key when needed
function getAdminFunctionKey() {

    if (adminFunctionKey) {
        return adminFunctionKey;
    }

    const enteredKey = prompt(
        "Enter the Campus Cafe admin Function key:"
    );

    if (!enteredKey || !enteredKey.trim()) {
        throw new Error("Admin Function key is required.");
    }

    adminFunctionKey = enteredKey.trim();

    return adminFunctionKey;
}


// Load all customer orders
async function loadOrders() {

    if (isUpdating) return;

    const tableBody = document.getElementById("orders-table-body");
    const adminMessage = document.getElementById("admin-message");

    adminMessage.textContent = "Loading orders...";

    try {

        const response = await fetch(`${API_BASE_URL}/orders`);
        const orders = await response.json();

        if (!response.ok) {
            throw new Error("Unable to load orders.");
        }

        tableBody.innerHTML = "";

        if (!Array.isArray(orders) || orders.length === 0) {

            tableBody.innerHTML = `
                <tr>
                    <td colspan="6">No orders found.</td>
                </tr>
            `;

            adminMessage.textContent = "No customer orders available.";
            return;
        }

        orders.forEach(function(order) {

            const row = document.createElement("tr");
            row.id = "order-" + order.order_id;

            const itemNames = (order.items || [])
                .map(item => `${item.name} (x${item.quantity || 1})`)
                .join(", ");

            const createdDate = order.created_at
                ? new Date(order.created_at).toLocaleString()
                : "Not available";

            row.innerHTML = `
                <td>${order.order_id}</td>
                <td>${itemNames}</td>
                <td>$${Number(order.total).toFixed(2)}</td>
                <td id="current-status-${order.order_id}">
                    ${order.status}
                </td>
                <td>
                    <select id="status-${order.order_id}">
                        <option value="Received">Received</option>
                        <option value="Preparing">Preparing</option>
                        <option value="Ready">Ready</option>
                        <option value="Completed">Completed</option>
                        <option value="Cancelled">Cancelled</option>
                    </select>

                    <button onclick="updateOrderStatus('${order.order_id}')">
                        Update
                    </button>
                </td>
                <td>${createdDate}</td>
            `;

            tableBody.appendChild(row);

            document.getElementById(
                "status-" + order.order_id
            ).value = order.status;

        });

        adminMessage.textContent =
            "Successfully loaded " + orders.length + " orders.";

    } catch (error) {

        adminMessage.textContent =
            "Unable to load orders. Please try again.";

        console.error(error);
    }
}


// Update order status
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

        const functionKey = getAdminFunctionKey();

        const response = await fetch(
            `${API_BASE_URL}/orders/${encodeURIComponent(orderId)}/status`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "x-functions-key": functionKey
                },
                body: JSON.stringify({
                    status: selectedStatus
                })
            }
        );

        const result = await response.json();

        if (response.status === 401 || response.status === 403) {
            adminFunctionKey = null;
            throw new Error(
                "Invalid Function key or insufficient permissions. Please try again."
            );
        }

        if (!response.ok) {
            throw new Error(result.error || "Status update failed.");
        }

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
