// Campus Cafe: whole environment in one resource group.
//
//   az deployment group what-if  -g rg-campus-cafe -p infrastructure/main.bicepparam
//   az deployment group create   -g rg-campus-cafe -p infrastructure/main.bicepparam
//
// See infrastructure/README.md before running against the live resource group.

targetScope = 'resourceGroup'

@description('Short environment label used in tags, e.g. prod or dev.')
param environmentName string = 'prod'

@description('Region for the Function App, storage and monitoring.')
param location string = resourceGroup().location

@description('Region for the disaster-recovery storage account.')
param drLocation string = 'canadaeast'

@description('Region for the Static Web App (limited list, Canada is not offered).')
param staticWebAppLocation string = 'eastus2'

// ---- Names (all parameters so a second environment can be stood up) ----
param storageAccountName string
param drStorageAccountName string

@description('Resource group that holds the DR storage account. Defaults to this group.')
param drResourceGroupName string = resourceGroup().name
param functionAppName string
param functionPlanName string = '${functionAppName}-plan'
param staticWebAppName string
param logAnalyticsName string = '${functionAppName}-logs'
param appInsightsName string = '${functionAppName}-ai'
param emailServiceName string
param communicationServiceName string

// ---- Behaviour ----
@description('Deploy ACS email and wire its settings into the Function App.')
param deployEmail bool = true

@description('Inbox for "New order" staff emails. Empty means customers only.')
param staffNotificationEmail string = ''

@description('Extra CORS origins on top of the Static Web App URL, e.g. a custom domain or http://localhost:5500 for local testing.')
param extraCorsOrigins array = []

@description('Turn on Function App Authentication for staff Bearer tokens.')
param enableStaffAuth bool = false

@description('Entra app registration client ID used by admin.html (public value).')
param entraClientId string = ''

@description('Email for monitoring alerts (HTTP 5xx, function failures, poison queue). Empty means no alerts.')
param alertEmail string = ''

@allowed([
  'Free'
  'Standard'
])
param staticWebAppSku string = 'Free'

@description('Allow storage account keys. Set false once nothing outside the app needs them.')
param allowSharedKeyAccess bool = true

@description('Scale-out ceiling for the Function App. Keeps cost bounded.')
param maximumInstanceCount int = 40

var tags = {
  app: 'campus-cafe'
  environment: environmentName
  managedBy: 'bicep'
}

module monitoring 'modules/monitoring.bicep' = {
  name: 'monitoring'
  params: {
    location: location
    workspaceName: logAnalyticsName
    appInsightsName: appInsightsName
    tags: tags
  }
}

module storage 'modules/storage.bicep' = {
  name: 'storage'
  params: {
    location: location
    storageAccountName: storageAccountName
    allowSharedKeyAccess: allowSharedKeyAccess
    tags: tags
  }
}

module drStorage 'modules/dr-storage.bicep' = {
  name: 'dr-storage'
  scope: resourceGroup(drResourceGroupName)
  params: {
    location: drLocation
    storageAccountName: drStorageAccountName
    allowSharedKeyAccess: allowSharedKeyAccess
    tags: tags
  }
}

module staticWebApp 'modules/static-web-app.bicep' = {
  name: 'static-web-app'
  params: {
    name: staticWebAppName
    location: staticWebAppLocation
    sku: staticWebAppSku
    tags: tags
  }
}

module communication 'modules/communication.bicep' = if (deployEmail) {
  name: 'communication'
  params: {
    emailServiceName: emailServiceName
    communicationServiceName: communicationServiceName
    tags: tags
  }
}

module functionApp 'modules/function-app.bicep' = {
  name: 'function-app'
  params: {
    location: location
    functionAppName: functionAppName
    planName: functionPlanName
    storageAccountName: storage.outputs.storageAccountName
    deploymentContainerUrl: storage.outputs.deploymentContainerUrl
    drStorageAccountName: drStorage.outputs.storageAccountName
    appInsightsConnectionString: monitoring.outputs.appInsightsConnectionString
    corsAllowedOrigins: concat([staticWebApp.outputs.url], extraCorsOrigins)
    maximumInstanceCount: maximumInstanceCount
    communicationServiceName: deployEmail ? communication!.outputs.communicationServiceName : ''
    emailSenderAddress: deployEmail ? communication!.outputs.senderAddress : ''
    staffNotificationEmail: staffNotificationEmail
    enableStaffAuth: enableStaffAuth
    entraClientId: entraClientId
    tags: tags
  }
}

module alerts 'modules/alerts.bicep' = if (!empty(alertEmail)) {
  name: 'alerts'
  params: {
    location: location
    appInsightsId: monitoring.outputs.appInsightsId
    functionAppId: resourceId('Microsoft.Web/sites', functionApp.outputs.functionAppName)
    alertEmail: alertEmail
    tags: tags
  }
}

module storageRoles 'modules/storage-roles.bicep' = {
  name: 'storage-roles'
  params: {
    principalId: functionApp.outputs.principalId
    storageAccountName: storage.outputs.storageAccountName
  }
}

module drStorageRole 'modules/dr-storage-role.bicep' = {
  name: 'dr-storage-role'
  scope: resourceGroup(drResourceGroupName)
  params: {
    principalId: functionApp.outputs.principalId
    drStorageAccountName: drStorage.outputs.storageAccountName
  }
}

output functionAppUrl string = 'https://${functionApp.outputs.defaultHostname}'
output staticWebAppUrl string = staticWebApp.outputs.url
output appInsightsName string = monitoring.outputs.appInsightsName
output emailSenderAddress string = deployEmail ? communication!.outputs.senderAddress : ''
