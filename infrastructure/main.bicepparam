using 'main.bicep'

// Values that match the resources that were created by hand in rg-campus-cafe.
// Check every <CHECK> line in the portal before running what-if against the live group.

param environmentName = 'prod'
param location = 'canadacentral'
param drLocation = 'canadaeast'

param storageAccountName = 'rgcampuscafebdf2'
param functionAppName = 'campuscafe-api-2107'
param staticWebAppName = 'campus-cafe-website'
param emailServiceName = 'campuscafe-email'
param communicationServiceName = 'campuscafe-communication'

// <CHECK> Name of the Canada East DR account (Function App > Environment variables > DR_STORAGE_ACCOUNT_NAME).
param drResourceGroupName = 'rg-campus-cafe-dr'
param drStorageAccountName = 'campuscafedr2107'   // in rg-campus-cafe-dr, canadaeast

// <CHECK> Region shown on the Static Web App overview page.
param staticWebAppLocation = 'eastus2'

// <CHECK> Names of the existing App Insights / plan, if any. Otherwise new ones are created with these names.
param functionPlanName = 'ASP-rgcampuscafe-b29a'   // existing Flex Consumption (FC1) plan
param appInsightsName = 'campuscafe-api-2107'   // existing App Insights
param logAnalyticsName = 'campuscafe-api-2107-logs'

param deployEmail = true
param alertEmail = 'jimipatel2107@gmail.com'   // docs/monitoring.md
param staffNotificationEmail = ''   // set at deploy time: -p staffNotificationEmail=you@example.com

// Fill these after the Entra app registration exists (docs/SETUP-admin-auth-and-email.md, Part B).
param enableStaffAuth = false
param entraClientId = ''
