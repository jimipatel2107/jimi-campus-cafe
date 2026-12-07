
// Store selected items
let cart = [];

// Function to add items to cart
function addToCart(name, price) {

    // Add selected item to cart
    cart.push({
        name: name,
        price: price
    });

    // Update cart display
    updateCart();
}

// Function to update shopping cart
function updateCart() {

    const cartItems = document.getElementById("cart-items");
    const cartTotal = document.getElementById("cart-total");

    // Clear previous cart display
    cartItems.innerHTML = "";

    let total = 0;

    // Display each selected item
    cart.forEach(function(item) {

        const li = document.createElement("li");

        li.textContent = item.name + " - $" + item.price.toFixed(2);

        cartItems.appendChild(li);

        total += item.price;
    });

    // Display empty cart message
    if (cart.length === 0) {
        cartItems.innerHTML = "<li>Your cart is empty.</li>";
    }

    // Display total price
    cartTotal.textContent = total.toFixed(2);
}


// Function to place an order
async function placeOrder() {

    const orderMessage = document.getElementById("order-message");

    if (cart.length === 0) {
        orderMessage.textContent =
            "Please add items before placing an order.";
        return;
    }

    orderMessage.textContent = "Processing your order...";

    try {

        const response = await fetch("http://localhost:7071/api/orders", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                items: cart
            })
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.message || "Order failed.");
        }

        orderMessage.textContent =
            "Thank you! Your order #" + result.order_id +
            " has been placed. Total: $" +
            Number(result.total).toFixed(2);

        // Clear cart after successful order
        cart = [];
        updateCart();

    } catch (error) {

        orderMessage.textContent =
            "Unable to place your order. Please try again.";

        console.error("Order error:", error);
    }
}


// Function to track an existing customer order
async function trackOrder() {

    const orderId = document
        .getElementById("tracking-order-id")
        .value.trim();

    const trackingResult =
        document.getElementById("tracking-result");

    // Check whether Order ID is entered
    if (orderId === "") {
        trackingResult.textContent =
            "Please enter your Order ID.";
        return;
    }

    trackingResult.textContent = "Checking your order...";

    try {

        // Send request to Azure Functions backend
        const response = await fetch(
            `http://localhost:7071/api/orders/${encodeURIComponent(orderId)}`
        );

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.message || "Order not found.");
        }

        // Get item names
        const items = result.items
            .map(item => item.name)
            .join(", ");

        // Display order details
        trackingResult.textContent =
            "Order ID: " + result.order_id +
            " | Items: " + items +
            " | Total: $" + Number(result.total).toFixed(2) +
            " | Status: " + result.order_status;

    } catch (error) {

        trackingResult.textContent =
            "Unable to find your order. Please check your Order ID.";

        console.error("Tracking error:", error);
    }
}
