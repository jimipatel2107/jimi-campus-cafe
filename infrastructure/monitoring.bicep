// Campus Cafe monitoring: Application Insights, an email action group,
// three alert rules and a workbook.
//
// Deploy into the existing resource group (see docs/monitoring.md):
//   az deployment group what-if  -g rg-campus-cafe -f infrastructure/monitoring.bicep
//   az deployment group create   -g rg-campus-cafe -f infrastructure/monitoring.bicep
//
// This template does NOT change the Function App itself. Linking the Function
// App to Application Insights is one app setting, which docs/monitoring.md sets
// with `az functionapp config appsettings set` (that command merges settings;
// a Bicep `sites/config appsettings` resource would replace all of them).

@description('Region for the new monitoring resources. Match the Function App.')
param location string = 'canadacentral'

@description('Name of the existing Function App to monitor.')
param functionAppName string = 'campuscafe-api-2107'

@description('Email address that receives alert notifications.')
param alertEmail string = 'jimipatel2107@gmail.com'

@description('Log Analytics workspace that stores the Application Insights data.')
param workspaceName string = 'log-campuscafe'

@description('Application Insights resource name.')
param appInsightsName string = 'appi-campuscafe-api-2107'

@description('Daily ingestion cap in GB for the workspace, to keep costs predictable. -1 means no cap.')
param dailyQuotaGb int = 1

@description('How often the log search alerts run and how much data each run looks at.')
@allowed([
  'PT5M'
  'PT10M'
  'PT15M'
])
param logAlertFrequency string = 'PT5M'

// ---------------------------------------------------------------------------
// Existing Function App (read only, used as the scope of the 5xx alert)
// ---------------------------------------------------------------------------

resource functionApp 'Microsoft.Web/sites@2023-12-01' existing = {
  name: functionAppName
}

// ---------------------------------------------------------------------------
// Log Analytics + Application Insights
// ---------------------------------------------------------------------------

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: workspaceName
  location: location
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
    workspaceCapping: {
      dailyQuotaGb: dailyQuotaGb
    }
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: workspace.id
    IngestionMode: 'LogAnalytics'
    publicNetworkAccessForIngestion: 'Enabled'
    publicNetworkAccessForQuery: 'Enabled'
  }
}

// ---------------------------------------------------------------------------
// Email action group
// ---------------------------------------------------------------------------

resource actionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: 'ag-campuscafe-email'
  location: 'global'
  properties: {
    groupShortName: 'cafealerts' // max 12 characters, shown in the email
    enabled: true
    emailReceivers: [
      {
        name: 'owner-email'
        emailAddress: alertEmail
        useCommonAlertSchema: true
      }
    ]
  }
}

// ---------------------------------------------------------------------------
// Alert 1: the API returned HTTP 5xx
// Platform metric of the Function App. Works even if Application Insights
// is not linked or is dropping data, so it is the independent safety net.
// ---------------------------------------------------------------------------

resource http5xxAlert 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'alert-campuscafe-http-5xx'
  location: 'global'
  properties: {
    description: 'Campus Cafe API returned one or more HTTP 5xx responses in the last 5 minutes.'
    severity: 1
    enabled: true
    scopes: [
      functionApp.id
    ]
    evaluationFrequency: 'PT1M'
    windowSize: 'PT5M'
    autoMitigate: true
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          criterionType: 'StaticThresholdCriterion'
          name: 'Http5xx'
          metricNamespace: 'Microsoft.Web/sites'
          metricName: 'Http5xx'
          operator: 'GreaterThan'
          threshold: 0
          timeAggregation: 'Total'
        }
      ]
    }
    actions: [
      {
        actionGroupId: actionGroup.id
      }
    ]
  }
}

// ---------------------------------------------------------------------------
// Alert 2: any function execution failed
// Covers every trigger: HTTP (server errors only, 4xx client errors are
// excluded), the order and notify queue triggers, and the nightly backup
// and purge timers.
// ---------------------------------------------------------------------------

resource functionFailureAlert 'Microsoft.Insights/scheduledQueryRules@2023-12-01' = {
  name: 'alert-campuscafe-function-failures'
  location: location
  properties: {
    displayName: 'Campus Cafe: function execution failures'
    description: 'One or more Azure Function executions failed (unhandled exception or 5xx).'
    severity: 2
    enabled: true
    scopes: [
      appInsights.id
    ]
    evaluationFrequency: logAlertFrequency
    windowSize: logAlertFrequency
    autoMitigate: false
    criteria: {
      allOf: [
        {
          query: '''
requests
| where success == false
| where not(resultCode startswith "4")
| summarize Failures = count() by FunctionName = operation_Name
'''
          timeAggregation: 'Total'
          metricMeasureColumn: 'Failures'
          dimensions: [
            {
              name: 'FunctionName'
              operator: 'Include'
              values: [
                '*'
              ]
            }
          ]
          operator: 'GreaterThan'
          threshold: 0
          failingPeriods: {
            numberOfEvaluationPeriods: 1
            minFailingPeriodsToAlert: 1
          }
        }
      ]
    }
    actions: {
      actionGroups: [
        actionGroup.id
      ]
    }
  }
}

// ---------------------------------------------------------------------------
// Alert 3: a message was moved to a poison queue
// After 5 failed attempts the Functions queue extension moves the message to
// cafe-orders-poison or notify-poison and logs
// "Message has reached MaxDequeueCount of 5. Moving message to queue '...-poison'."
// A poisoned notify message means a customer did not get their email.
// ---------------------------------------------------------------------------

resource poisonQueueAlert 'Microsoft.Insights/scheduledQueryRules@2023-12-01' = {
  name: 'alert-campuscafe-poison-queue'
  location: location
  properties: {
    displayName: 'Campus Cafe: message moved to poison queue'
    description: 'A queue message failed 5 times and was moved to cafe-orders-poison or notify-poison.'
    severity: 1
    enabled: true
    scopes: [
      appInsights.id
    ]
    evaluationFrequency: logAlertFrequency
    windowSize: logAlertFrequency
    autoMitigate: false
    criteria: {
      allOf: [
        {
          query: '''
traces
| where message has "MaxDequeueCount" and message has "-poison"
| extend PoisonQueue = extract(@"queue '([^']+)'", 1, message)
| summarize Poisoned = count() by PoisonQueue
'''
          timeAggregation: 'Total'
          metricMeasureColumn: 'Poisoned'
          dimensions: [
            {
              name: 'PoisonQueue'
              operator: 'Include'
              values: [
                '*'
              ]
            }
          ]
          operator: 'GreaterThan'
          threshold: 0
          failingPeriods: {
            numberOfEvaluationPeriods: 1
            minFailingPeriodsToAlert: 1
          }
        }
      ]
    }
    actions: {
      actionGroups: [
        actionGroup.id
      ]
    }
  }
}

// ---------------------------------------------------------------------------
// Workbook: one page with the queries from docs/monitoring.md
// ---------------------------------------------------------------------------

var workbookContent = loadJsonContent('monitoring-workbook.json')

resource workbook 'Microsoft.Insights/workbooks@2023-06-01' = {
  name: guid(resourceGroup().id, 'campuscafe-monitoring-workbook')
  location: location
  kind: 'shared'
  properties: {
    displayName: 'Campus Cafe API health'
    category: 'workbook'
    sourceId: appInsights.id
    serializedData: string(workbookContent)
  }
}

output appInsightsName string = appInsights.name
output appInsightsConnectionString string = appInsights.properties.ConnectionString
output actionGroupId string = actionGroup.id
output workbookId string = workbook.id
