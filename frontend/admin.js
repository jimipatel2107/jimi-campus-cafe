
// Load all customer orders
async function loadOrders() {

    const tableBody = document.getElementById("orders-table-body");
    const adminMessage = document.getElementById("admin-message");

    adminMessage.textContent = "Loading orders...";

    try {

        // Request all orders from Azure Functions
        const response = await fetch(
            "http://localhost:7071/api/orders"
        );

        const result = await response.json();

        if (!response.ok) {
            throw new Error("Unable to load orders.");
        }

        // Clear existing table rows
        tableBody.innerHTML = "";

        // Check whether orders exist
        if (result.orders.length === 0) {

            tableBody.innerHTML = `
                <tr>
                    <td colspan="6">No orders found.</td>
                </tr>
            `;

            adminMessage.textContent = "No customer orders available.";
            return;
        }

        // Display each order
        result.orders.forEach(function(order) {

            const row = document.createElement("tr");

            const itemNames = order.items
                .map(item => item.name)
                .join(", ");

            const createdDate = new Date(order.created_at)
                .toLocaleString();

            row.innerHTML = `
                <td>${order.order_id}</td>
                <td>${itemNames}</td>
                <td>$${Number(order.total).toFixed(2)}</td>
                <td>${order.status}</td>

                <td>
                    <select id="status-${order.order_id}">
                        <option value="Received">Received</option>
                        <option value="Preparing">Preparing</option>
                        <option value="Ready">Ready</option>
                        <option value="Completed">Completed</option>
                    </select>

                    <button onclick="updateOrderStatus('${order.order_id}')">
                        Update
                    </button>
                </td>

                <td>${createdDate}</td>
            `;

            tableBody.appendChild(row);

            // Show the current order status in the dropdown
            document.getElementById(
                "status-" + order.order_id
            ).value = order.status;

        });

        adminMessage.textContent =
            "Successfully loaded " + result.total_orders + " orders.";

    } catch (error) {

        adminMessage.textContent =
            "Unable to load orders. Please try again.";

        console.error("Admin Dashboard Error:", error);
    }
}


// Update the status of an order
async function updateOrderStatus(orderId) {

    const selectedStatus = document.getElementById(
        "status-" + orderId
    ).value;

    const adminMessage = document.getElementById("admin-message");

    adminMessage.textContent = "Updating order status...";

    try {

        // Send the new status to Azure Functions
        const response = await fetch(
            `http://localhost:7071/api/orders/${orderId}/status`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    status: selectedStatus
                })
            }
        );

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.message || "Status update failed.");
        }

        adminMessage.textContent =
            "Order " + orderId +
            " updated to " + result.order_status + ".";

        // Reload orders to display the latest status
        await loadOrders();

    } catch (error) {

        adminMessage.textContent =
            "Unable to update order status.";

        console.error("Status Update Error:", error);
    }
}

