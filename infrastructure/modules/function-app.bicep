// Python Function App on the Flex Consumption plan, with a system-assigned managed identity.
// The identity is what DefaultAzureCredential uses in backend/function_app.py.

@description('Azure region.')
param location string

@description('Function App name. Becomes <name>.azurewebsites.net.')
param functionAppName string

@description('Flex Consumption plan name.')
param planName string

@description('Name of the primary storage account (host storage + app data).')
param storageAccountName string

@description('Blob container URL that holds the deployment package.')
param deploymentContainerUrl string

@description('Name of the DR storage account. Passed to the app as DR_STORAGE_ACCOUNT_NAME.')
param drStorageAccountName string

@description('Application Insights connection string.')
param appInsightsConnectionString string

@description('Browser origins allowed to call the API (CORS). Normally the Static Web App URL.')
param corsAllowedOrigins array

@description('Python version.')
@allowed([
  '3.11'
  '3.12'
])
param pythonVersion string = '3.12'

@description('Max instances the app can scale out to. Low numbers cap cost.')
@minValue(1)
@maxValue(1000)
param maximumInstanceCount int = 40

@description('Memory per instance in MB.')
@allowed([
  512
  2048
  4096
])
param instanceMemoryMB int = 2048

@description('Communication Services resource name. Empty skips email settings.')
param communicationServiceName string = ''

@description('MailFrom address for order emails.')
param emailSenderAddress string = ''

@description('Inbox that gets a "New order" email for every order. Empty means customers only.')
param staffNotificationEmail string = ''

@description('Turn on App Service Authentication (Easy Auth) for staff tokens. Needs entraClientId.')
param enableStaffAuth bool = false

@description('Application (client) ID of the Entra app registration used by admin.html. Public, not a secret.')
param entraClientId string = ''

@description('Directory (tenant) ID. Defaults to the tenant you deploy into.')
param entraTenantId string = tenant().tenantId

param tags object = {}

resource communicationService 'Microsoft.Communication/communicationServices@2023-04-01' existing = if (!empty(communicationServiceName)) {
  name: communicationServiceName
}

// Email settings are only added when ACS is part of the deployment.
// The connection string is read from ACS at deploy time. It is never stored in Git.
var emailSettings = empty(communicationServiceName)
  ? {}
  : union(
      {
        ACS_CONNECTION_STRING: communicationService!.listKeys().primaryConnectionString
        EMAIL_SENDER_ADDRESS: emailSenderAddress
      },
      empty(staffNotificationEmail) ? {} : { STAFF_NOTIFICATION_EMAIL: staffNotificationEmail }
    )

var baseSettings = {
  // Identity-based host storage: no account key in app settings.
  AzureWebJobsStorage__accountName: storageAccountName
  AzureWebJobsStorage__credential: 'managedidentity'
  APPLICATIONINSIGHTS_CONNECTION_STRING: appInsightsConnectionString
  AZURE_STORAGE_ACCOUNT_NAME: storageAccountName
  DR_STORAGE_ACCOUNT_NAME: drStorageAccountName
}

resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: planName
  location: location
  tags: tags
  kind: 'functionapp'
  sku: {
    name: 'FC1'
    tier: 'FlexConsumption'
  }
  properties: {
    reserved: true
  }
}

resource functionApp 'Microsoft.Web/sites@2024-04-01' = {
  name: functionAppName
  location: location
  tags: tags
  kind: 'functionapp,linux'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: deploymentContainerUrl
          authentication: {
            type: 'SystemAssignedIdentity'
          }
        }
      }
      scaleAndConcurrency: {
        maximumInstanceCount: maximumInstanceCount
        instanceMemoryMB: instanceMemoryMB
      }
      runtime: {
        name: 'python'
        version: pythonVersion
      }
    }
    siteConfig: {
      minTlsVersion: '1.2'
      ftpsState: 'Disabled'
      cors: {
        allowedOrigins: corsAllowedOrigins
        supportCredentials: false
      }
    }
  }
}

resource appSettings 'Microsoft.Web/sites/config@2024-04-01' = {
  parent: functionApp
  name: 'appsettings'
  properties: union(baseSettings, emailSettings)
}

// Easy Auth: validates the staff Bearer token and fills X-MS-CLIENT-PRINCIPAL.
// Anonymous requests are still allowed so customers can order and track orders.
resource authSettings 'Microsoft.Web/sites/config@2024-04-01' = if (enableStaffAuth) {
  parent: functionApp
  name: 'authsettingsV2'
  properties: {
    platform: {
      enabled: true
    }
    globalValidation: {
      requireAuthentication: false
      unauthenticatedClientAction: 'AllowAnonymous'
    }
    identityProviders: {
      azureActiveDirectory: {
        enabled: true
        registration: {
          clientId: entraClientId
          openIdIssuer: 'https://sts.windows.net/${entraTenantId}/v2.0'
        }
        validation: {
          allowedAudiences: [
            'api://${entraClientId}'
          ]
        }
      }
    }
    login: {
      tokenStore: {
        enabled: false
      }
    }
  }
}

output functionAppName string = functionApp.name
output principalId string = functionApp.identity.principalId
output defaultHostname string = functionApp.properties.defaultHostName
