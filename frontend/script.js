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
function placeOrder() {

    const orderMessage = document.getElementById("order-message");

    // Check whether cart is empty
    if (cart.length === 0) {
        orderMessage.textContent = "Please add items before placing an order.";
        return;
    }

    // Generate a simple order number
    const orderNumber = Math.floor(1000 + Math.random() * 9000);

    // Display confirmation
    orderMessage.textContent =
        "Thank you! Your order #" + orderNumber + " has been placed.";

    // Clear cart
    cart = [];

    updateCart();
}