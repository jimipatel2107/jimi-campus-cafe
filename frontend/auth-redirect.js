(function() {
    const config = window.CAMPUS_CAFE_AUTH || {};
    const message = document.getElementById("auth-redirect-message");

    const msalInstance = new msal.PublicClientApplication({
        auth: {
            clientId: config.clientId,
            authority: "https://login.microsoftonline.com/" + config.tenantId,
            redirectUri: window.location.origin + "/auth-redirect.html",
            navigateToLoginRequestUrl: false
        },
        cache: {
            cacheLocation: "sessionStorage"
        }
    });

    msalInstance.initialize()
        .then(function() {
            return msalInstance.handleRedirectPromise();
        })
        .then(function() {
            window.location.replace("/admin.html");
        })
        .catch(function(error) {
            console.error("Sign-in error:", error);
            message.textContent =
                "Microsoft sign-in failed: " + (error.errorMessage || error.message);
        });
})();
