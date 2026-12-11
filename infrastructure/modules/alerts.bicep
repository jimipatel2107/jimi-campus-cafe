// Alerting for the Campus Cafe Function App: an email action group, three
// alert rules and a workbook. Used by main.bicep (full environment) and by
// monitoring.bicep (add monitoring to the live group on its own).
// See docs/monitoring.md for what each alert catches and how to test it.

@description('Region for the log alert rules and the workbook.')
param location string

@description('Resource ID of the Application Insights component the log alerts query.')
param appInsightsId string

@description('Resource ID of the Function App. Kept for callers; not used since the 5xx alert moved to a log query.')
param functionAppId string

@description('Email address that receives alert notifications.')
param alertEmail string

@description('How often the log search alerts run and how much data each run looks at.')
@allowed([
  'PT5M'
  'PT10M'
  'PT15M'
])
param logAlertFrequency string = 'PT5M'

param tags object = {}

// ---------------------------------------------------------------------------
// Email action group
// ---------------------------------------------------------------------------

resource actionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: 'ag-campuscafe-email'
  location: 'global'
  tags: tags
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
// Log alert on Application Insights requests. The Function App runs on the
// Flex Consumption plan, which has no Http5xx platform metric.
// ---------------------------------------------------------------------------

resource http5xxAlert 'Microsoft.Insights/scheduledQueryRules@2023-12-01' = {
  name: 'alert-campuscafe-http-5xx'
  location: location
  tags: tags
  properties: {
    displayName: 'Campus Cafe: API returned HTTP 5xx'
    description: 'Campus Cafe API returned one or more HTTP 5xx responses.'
    severity: 1
    enabled: true
    scopes: [
      appInsightsId
    ]
    evaluationFrequency: logAlertFrequency
    windowSize: logAlertFrequency
    autoMitigate: false
    criteria: {
      allOf: [
        {
          query: '''
requests
| where toint(resultCode) >= 500
| summarize Errors = count()
'''
          timeAggregation: 'Total'
          metricMeasureColumn: 'Errors'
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
// Alert 2: any function execution failed
// Covers every trigger: HTTP (server errors only, 4xx client errors are
// excluded), the order and notify queue triggers, and the nightly backup
// and purge timers.
// ---------------------------------------------------------------------------

resource functionFailureAlert 'Microsoft.Insights/scheduledQueryRules@2023-12-01' = {
  name: 'alert-campuscafe-function-failures'
  location: location
  tags: tags
  properties: {
    displayName: 'Campus Cafe: function execution failures'
    description: 'One or more Azure Function executions failed (unhandled exception or 5xx).'
    severity: 2
    enabled: true
    scopes: [
      appInsightsId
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
  tags: tags
  properties: {
    displayName: 'Campus Cafe: message moved to poison queue'
    description: 'A queue message failed 5 times and was moved to cafe-orders-poison or notify-poison.'
    severity: 1
    enabled: true
    scopes: [
      appInsightsId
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
  tags: tags
  kind: 'shared'
  properties: {
    displayName: 'Campus Cafe API health'
    category: 'workbook'
    sourceId: appInsightsId
    serializedData: string(workbookContent)
  }
}

output actionGroupId string = actionGroup.id
output workbookId string = workbook.id
