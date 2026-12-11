// Microsoft Entra settings for the admin dashboard.
// These are public identifiers, not secrets. Fill them in from the
// app registration that protects the Function App (Azure portal >
// Microsoft Entra ID > App registrations > your app > Overview).
window.CAMPUS_CAFE_AUTH = {
    // "Directory (tenant) ID"
    tenantId: "REPLACE_WITH_TENANT_ID",

    // "Application (client) ID"
    clientId: "REPLACE_WITH_CLIENT_ID",

    // Expose an API > scope. Usually api://<client-id>/user_impersonation
    apiScope: "REPLACE_WITH_API_SCOPE"
};
