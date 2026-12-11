// Microsoft Entra settings for the admin dashboard.
// These are public identifiers, not secrets. Fill them in from the
// app registration that protects the Function App (Azure portal >
// Microsoft Entra ID > App registrations > your app > Overview).
window.CAMPUS_CAFE_AUTH = {
    // "Directory (tenant) ID"
    tenantId: "63333e1c-fc91-4804-8084-efb8a35ebc10",

    // "Application (client) ID"
    clientId: "60a43992-2e53-489c-bfdd-e972aadf18f5",

    // Expose an API > scope. Usually api://<client-id>/user_impersonation
    apiScope: "api://60a43992-2e53-489c-bfdd-e972aadf18f5/user_impersonation"
};
