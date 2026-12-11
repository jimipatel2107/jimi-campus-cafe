// Primary storage account (Canada Central): orders table, queues, backup container,
// and the Flex Consumption deployment-package container.

@description('Azure region.')
param location string

@description('Globally unique storage account name (3-24 lowercase letters and numbers).')
@minLength(3)
@maxLength(24)
param storageAccountName string

@description('SKU. Standard_LRS matches what was created by hand.')
param skuName string = 'Standard_LRS'

@description('Allow account-key (shared key) auth. The app itself uses managed identity, so this can be false once nothing else needs keys.')
param allowSharedKeyAccess bool = true

@description('Blob soft-delete retention in days. 0 turns soft delete off.')
@minValue(0)
@maxValue(365)
param blobSoftDeleteDays int = 7

@description('Table that stores orders. Must match table_name in backend/function_app.py.')
param ordersTableName string = 'CafeOrders'

@description('Queues the backend reads and writes, plus their poison queues.')
param queueNames array = [
  'cafe-orders'
  'cafe-orders-poison'
  'notify'
  'notify-poison'
]

@description('Container for nightly order backups. Must match backup_container_name in backend/function_app.py.')
param backupContainerName string = 'campuscafe-backups'

@description('Days to keep nightly backup files before they are deleted. Must match BACKUP_RETENTION_DAYS in backend/function_app.py.')
@minValue(1)
param backupRetentionDays int = 30

@description('Turn on the lifecycle rule that deletes backup files older than backupRetentionDays. Off by default: when turned on, Azure also deletes backups that already exist and are older than that, which cannot be undone (beyond soft delete).')
param enableBackupExpiry bool = false

@description('Container that holds the Function App deployment package (Flex Consumption).')
param deploymentContainerName string = 'app-package'

param tags object = {}

resource storageAccount 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageAccountName
  location: location
  tags: tags
  sku: {
    name: skuName
  }
  kind: 'StorageV2'
  properties: {
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
    minimumTlsVersion: 'TLS1_2'
    allowSharedKeyAccess: allowSharedKeyAccess
    defaultToOAuthAuthentication: true
    accessTier: 'Hot'
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storageAccount
  name: 'default'
  properties: {
    deleteRetentionPolicy: {
      enabled: blobSoftDeleteDays > 0
      days: blobSoftDeleteDays > 0 ? max(blobSoftDeleteDays, 1) : null
    }
  }
}

resource backupContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: backupContainerName
  properties: {
    publicAccess: 'None'
  }
}

resource deploymentContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: deploymentContainerName
  properties: {
    publicAccess: 'None'
  }
}

resource queueService 'Microsoft.Storage/storageAccounts/queueServices@2023-05-01' = {
  parent: storageAccount
  name: 'default'
}

resource queues 'Microsoft.Storage/storageAccounts/queueServices/queues@2023-05-01' = [
  for queueName in queueNames: {
    parent: queueService
    name: queueName
  }
]

resource tableService 'Microsoft.Storage/storageAccounts/tableServices@2023-05-01' = {
  parent: storageAccount
  name: 'default'
}

resource ordersTable 'Microsoft.Storage/storageAccounts/tableServices/tables@2023-05-01' = {
  parent: tableService
  name: ordersTableName
}

// Deletes old backup files even if the backup function stops running.
// Backups contain customer names and emails, which must not be kept forever.
// The lifecycle engine runs about once a day, so deletion can lag by a day.
resource backupLifecycle 'Microsoft.Storage/storageAccounts/managementPolicies@2023-05-01' = if (enableBackupExpiry) {
  parent: storageAccount
  name: 'default'
  properties: {
    policy: {
      rules: [
        {
          name: 'expire-order-backups'
          enabled: true
          type: 'Lifecycle'
          definition: {
            filters: {
              blobTypes: [
                'blockBlob'
              ]
              prefixMatch: [
                '${backupContainerName}/orders-backup-'
              ]
            }
            actions: {
              baseBlob: {
                delete: {
                  daysAfterCreationGreaterThan: backupRetentionDays
                }
              }
            }
          }
        }
      ]
    }
  }
}

output storageAccountId string = storageAccount.id
output storageAccountName string = storageAccount.name
output blobEndpoint string = storageAccount.properties.primaryEndpoints.blob
output deploymentContainerUrl string = '${storageAccount.properties.primaryEndpoints.blob}${deploymentContainerName}'
