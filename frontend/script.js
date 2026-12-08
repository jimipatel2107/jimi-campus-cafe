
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

    if (cart.length === 0) {

        orderMessage.textContent =
            "Please add items before placing an order.";

        return;
    }

    orderMessage.textContent = "Processing your order...";

    try {

        const response = await fetch(
            "http://localhost:7071/api/orders",
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    items: cart
                })
            }
        );

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || result.message || "Order failed.");
        }

        orderMessage.textContent =
            "Thank you! Your order #" + result.order_id +
            " has been placed. Total: $" +
            Number(result.total).toFixed(2);

        cart = [];

        updateCart();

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
            `http://localhost:7071/api/orders/${encodeURIComponent(orderId)}`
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
