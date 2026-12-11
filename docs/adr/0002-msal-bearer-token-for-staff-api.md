# ADR 0002: Authenticate staff API calls with an MSAL Bearer token, not the SWA cookie

- Status: Accepted
- Date: 2026-12 (implemented in PR #1, redirect fix in PR #3)

## Context

Staff use `admin.html` on the Static Web App
(`polite-coast-0e897740f.4.azurestaticapps.net`). The API is a separate
Function App (`campuscafe-api-2107-...azurewebsites.net`). The backend only
accepts staff calls when `X-MS-CLIENT-PRINCIPAL` carries the
`CampusCafe.Staff` role.

The first version relied on the SWA login. That cookie belongs to the
`azurestaticapps.net` domain, so the browser never sends it to
`azurewebsites.net`. Every staff call arrived with a valid function key and no
identity, and got 403.

Options considered:

1. **SWA linked backend.** Link the Function App to the SWA so `/api/*` is
   proxied and SWA passes the user's identity. Needs the SWA Standard plan
   (paid), and the linked Function App then only accepts traffic from the SWA,
   which changes how customers reach the API.
2. **Move the API into SWA managed functions.** Rewrite deployment; managed
   functions do not support queue or timer triggers, so the backend would be
   split across two hosts.
3. **MSAL in the browser + Easy Auth on the Function App.** `admin.js` gets an
   Entra access token for `api://<client-id>/user_impersonation` and sends it
   as `Authorization: Bearer`. Function App Authentication validates it and
   sets `X-MS-CLIENT-PRINCIPAL` with the app roles.

## Decision

Option 3. It works on the free SWA plan, keeps the existing Function App and
its triggers unchanged, and keeps `has_staff_role` as the single role check.

Easy Auth is set to **Allow unauthenticated access**, so customer endpoints
stay public, and the role check happens in code.

Microsoft sign-in returns to `auth-redirect.html`, a public page, which
processes the response and then opens `admin.html`. Returning straight to
`admin.html` failed intermittently because SWA could intercept that protected
route before MSAL read the auth code.

## Consequences

Good:

- Per-person identity on every staff API call; revoking a person's role
  assignment in Entra removes their access.
- No paid plan, no change to customer traffic.

Bad, and accepted:

- Staff sign in twice on first visit (SWA login for the page, MSAL for the
  API). Both use the same Entra account, so the second is usually silent.
- CORS must allow the SWA origin on the Function App.
- More moving parts to configure by hand: app role, SPA redirect URI, exposed
  scope, allowed token audience, role assignment. A mistake in any of them
  shows up as 401 or 403 (see the table in [api.md](../api.md)).
- Roles are fixed in the token at issue time; a newly assigned role needs a
  sign-out and sign-in.
- The function key is still required on top of the token. That is a separate
  decision and is questioned in [security.md S4](../security.md#s4-medium-function-key-is-typed-into-the-browser).
