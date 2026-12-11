
// Azure Function App API URL
const API_BASE_URL = "https://campuscafe-api-2107-cqatb2erb9eph3hq.canadacentral-01.azurewebsites.net/api";

// Store selected items
let cart = [];


// Add items to cart
function addToCart(name, price) {

    cart.push({
        name: name,
        price: Number(price),
        quantity: 1
    });

    updateCart();
}


// Update shopping cart
function updateCart() {

    const cartItems = document.getElementById("cart-items");
    const cartTotal = document.getElementById("cart-total");

    cartItems.innerHTML = "";

    let total = 0;

    cart.forEach(function(item) {

        const li = document.createElement("li");

        li.textContent =
            item.name + " x " + item.quantity +
            " - $" + (item.price * item.quantity).toFixed(2);

        cartItems.appendChild(li);

        total += item.price * item.quantity;
    });

    if (cart.length === 0) {
        cartItems.innerHTML = "<li>Your cart is empty.</li>";
    }

    cartTotal.textContent = total.toFixed(2);
}


// Place an order
async function placeOrder() {

    const orderMessage = document.getElementById("order-message");

    const customerName = document
        .getElementById("customer-name")
        .value.trim();

    const customerEmail = document
        .getElementById("customer-email")
        .value.trim();

    // Check cart
    if (cart.length === 0) {

        orderMessage.textContent =
            "Please add items before placing an order.";

        return;
    }

    // Check customer name
    if (!customerName) {

        orderMessage.textContent =
            "Please enter your full name.";

        return;
    }

    if (customerName.length > 100) {

        orderMessage.textContent =
            "Your name must be 100 characters or fewer.";

        return;
    }

    // Check customer email
    const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

    if (!emailPattern.test(customerEmail) || customerEmail.length > 254) {

        orderMessage.textContent =
            "Please enter a valid email address.";

        return;
    }

    orderMessage.textContent = "Processing your order...";

    try {

        const response = await fetch(
            `${API_BASE_URL}/orders`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    customer_name: customerName,
                    customer_email: customerEmail,
                    items: cart
                })
            }
        );

        const result = await response.json();

        if (!response.ok) {
            throw new Error(
                result.error || result.message || "Order failed."
            );
        }

        orderMessage.textContent =
            "Thank you, " + customerName +
            "! Your order #" + result.order_id +
            " has been placed. Total: $" +
            Number(result.total).toFixed(2) +
            ". A confirmation email is on its way to " +
            customerEmail + ".";

        cart = [];

        updateCart();

        document.getElementById("customer-name").value = "";
        document.getElementById("customer-email").value = "";

    } catch (error) {

        orderMessage.textContent =
            "Unable to place your order. Please try again.";

        console.error("Order error:", error);
    }
}


// Track an order
async function trackOrder() {

    const orderId = document
        .getElementById("tracking-order-id")
        .value.trim();

    const trackingResult =
        document.getElementById("tracking-result");

    if (orderId === "") {

        trackingResult.textContent =
            "Please enter your Order ID.";

        return;
    }

    trackingResult.textContent = "Checking your order...";

    try {

        const response = await fetch(
            `${API_BASE_URL}/orders/${encodeURIComponent(orderId)}`
        );

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Order not found.");
        }

        const items = (result.items || [])
            .map(item => item.name + " x " + (item.quantity || 1))
            .join(", ");

        trackingResult.textContent =
            "Order ID: " + result.order_id +
            " | Items: " + items +
            " | Total: $" + Number(result.total).toFixed(2) +
            " | Status: " + result.status;

    } catch (error) {

        trackingResult.textContent =
            "Unable to find your order. Please check your Order ID.";

        console.error("Tracking error:", error);
    }
}
