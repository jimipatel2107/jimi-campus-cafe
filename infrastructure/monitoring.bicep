// Add monitoring to the LIVE resource group on its own, without deploying
// main.bicep: Log Analytics + Application Insights (same module and same names
// as main.bicep, so the two never create duplicates), plus the alerts and
// workbook from modules/alerts.bicep.
//
//   az deployment group what-if -g rg-campus-cafe -f infrastructure/monitoring.bicep
//   az deployment group create  -g rg-campus-cafe -f infrastructure/monitoring.bicep
//
// This does NOT change the Function App. Linking it to Application Insights is
// one app setting, set with `az functionapp config appsettings set` (see
// docs/monitoring.md). That command merges settings; a Bicep
// `sites/config appsettings` resource would replace all of them.

@description('Region for the monitoring resources. Match the Function App.')
param location string = 'canadacentral'

@description('Name of the existing Function App to monitor.')
param functionAppName string = 'campuscafe-api-2107'

@description('Must match logAnalyticsName in main.bicepparam.')
param logAnalyticsName string = '${functionAppName}-logs'

@description('Must match appInsightsName in main.bicepparam.')
param appInsightsName string = '${functionAppName}-ai'

@description('Email address that receives alert notifications.')
param alertEmail string = 'jimipatel2107@gmail.com'

@allowed([
  'PT5M'
  'PT10M'
  'PT15M'
])
param logAlertFrequency string = 'PT5M'

var tags = {
  app: 'campus-cafe'
  environment: 'prod'
  managedBy: 'bicep'
}

resource functionApp 'Microsoft.Web/sites@2023-12-01' existing = {
  name: functionAppName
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

module alerts 'modules/alerts.bicep' = {
  name: 'alerts'
  params: {
    location: location
    appInsightsId: monitoring.outputs.appInsightsId
    functionAppId: functionApp.id
    alertEmail: alertEmail
    logAlertFrequency: logAlertFrequency
    tags: tags
  }
}

output appInsightsName string = monitoring.outputs.appInsightsName
output actionGroupId string = alerts.outputs.actionGroupId
output workbookId string = alerts.outputs.workbookId
