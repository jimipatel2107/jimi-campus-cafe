# Campus Café – Serverless Order Tracking System
A cloud-based café ordering and order-tracking application built using Microsoft Azure.

## Project Overview
Campus Café allows customers to browse a menu, place orders, and track their order status through a customer-facing website. An administration dashboard allows staff to view and manage orders.

The application uses Azure serverless services to process and store order information without managing traditional servers.

## Live Application

- **Customer Website:** [https://polite-coast-0e897740f.4.azurestaticapps.net](https://polite-coast-0e897740f.4.azurestaticapps.net)
- **Admin Dashboard:** [https://polite-coast-0e897740f.4.azurestaticapps.net/admin.html](https://polite-coast-0e897740f.4.azurestaticapps.net/admin.html)
- **Backend API:** Hosted on Azure Functions.

## Technology Stack

- **Frontend:** HTML, CSS, JavaScript
- **Hosting:** Azure Static Web Apps
- **Backend:** Azure Functions (Python 3.12)
- **Database:** Azure Table Storage
- **Messaging:** Azure Queue Storage
- **Cloud Platform:** Microsoft Azure
- **Testing:** Pytest

## Architecture
The application uses a serverless architecture:

1. Customers access the website hosted on Azure Static Web Apps.
2. The frontend communicates with the backend through Azure Functions HTTP APIs.
3. Order information is stored in Azure Table Storage.
4. Azure Queue Storage supports asynchronous order processing.
5. The administration dashboard retrieves orders and supports order management.
6. Azure services provide hosting, storage, monitoring, and application infrastructure.

## Main Features

### Customer Website

- Browse available café menu items.
- Add products to a shopping cart.
- Enter customer name and email.
- Submit orders.
- Track order status.

### Order Management

- Retrieve and display customer orders.
- View order items and totals.
- Support order status transitions:

- Received
- Preparing
- Ready
- Completed
- Cancelled

### Security

- Microsoft Entra ID authentication for staff access.
- Azure Function key authentication for protected API operations.
- Staff-role authorization checks in the backend.
- Admin dashboard routes protected through Static Web Apps authentication.

## Azure Resources

| Resource | Name |
|---|---|
| Resource Group | `rg-campus-cafe` |
| Azure Function App | `campuscafe-api-2107` |
| Storage Account | `rgcampuscafebdf2` |
| Orders Table | `CafeOrders` |
| Order Queue | `cafe-orders` |
| Poison Queue | `cafe-orders-poison` |
| Notification Queue | `notify` |
| Static Web App | `campus-cafe-website` |

## Infrastructure as Code
All Azure resources above are described in Bicep under [`infrastructure/`](infrastructure/README.md) (`main.bicep` plus one module per service). See that README for validation, a safe test deployment, and the checks to run before deploying against the live resource group.

## Monitoring
Application Insights, three email alerts (HTTP 5xx, function failures, poison queue messages) and a workbook are defined in `infrastructure/modules/alerts.bicep`. Deployment steps, KQL queries and how to test each alert are in [docs/monitoring.md](docs/monitoring.md).

## Disaster Recovery Validation
A disaster recovery restore test was performed using a backup stored in a separate Canada East disaster recovery storage account.

Validation results:

- Backup records: 12
- Restored records: 12
- All order IDs matched: Yes
- All restored records verified: Yes

The restore was tested using the separate `CafeOrdersDRTest` table. The production orders table was not modified.

## Customer Data Retention
A 30-day customer data retention process is implemented.

The scheduled purge function removes customer names and email addresses from orders older than 30 days while preserving order information.

Automated test coverage verifies that:

- Customer information is removed from old orders.
- Recent orders are not modified.
- Other order details are preserved.

## Testing
The project includes automated tests covering order processing, application functionality, and data retention.

Latest recorded test result:

- **61 tests passed**

Live checks against the deployed system, with expected results and screenshot
evidence, are listed in [`docs/test-matrix.md`](docs/test-matrix.md). How to
capture the evidence is in [`evidence/README.md`](evidence/README.md).

## Deployment
The frontend is hosted through Azure Static Web Apps, while the backend runs on Azure Functions.

Both deploy automatically from `main`:

- **Frontend:** `.github/workflows/azure-static-web-apps-polite-coast-0e897740f.yml` deploys `frontend/` to the Static Web App.
- **Backend:** `.github/workflows/backend-deploy.yml` runs the tests, deploys `backend/` to `campuscafe-api-2107` using OIDC (no stored credentials), then smoke-tests the live API. One-time Azure setup: [docs/SETUP-backend-deploy.md](docs/SETUP-backend-deploy.md).

The application uses Azure Storage services for persistent order data and queue-based processing.

## Project Status
The customer-facing website, backend APIs, storage integration, disaster recovery validation, and data retention functionality have been implemented.

Final validation of the administration order-status update workflow and notification workflow remains outstanding.

## Documentation
Design docs, diagrams, API reference, ADRs and runbooks are in [docs/](docs/README.md).

## Repository
GitHub: [https://github.com/jimipatel2107/jimi-campus-cafe](https://github.com/jimipatel2107/jimi-campus-cafe)
