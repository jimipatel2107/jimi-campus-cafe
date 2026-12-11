// Disaster-recovery storage account in a second region (Canada East).
// The nightly backup function copies each backup here as well.

@description('Region for the DR copy. Should differ from the primary region.')
param location string

@description('Globally unique DR storage account name.')
@minLength(3)
@maxLength(24)
param storageAccountName string

@description('Container the backup function writes to. Must match "campuscafe-dr-backups" in backend/function_app.py.')
param containerName string = 'campuscafe-dr-backups'

@description('Days to keep nightly backup files before they are deleted. Must match BACKUP_RETENTION_DAYS in backend/function_app.py.')
@minValue(1)
param backupRetentionDays int = 30

@description('Turn on the lifecycle rule that deletes backup files older than backupRetentionDays. Off by default: when turned on, Azure also deletes backups that already exist and are older than that, which cannot be undone (beyond soft delete).')
param enableBackupExpiry bool = false

@description('Blob soft-delete retention in days. 0 turns soft delete off.')
@minValue(0)
@maxValue(365)
param blobSoftDeleteDays int = 7

param allowSharedKeyAccess bool = true

param tags object = {}

resource storageAccount 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageAccountName
  location: location
  tags: tags
  sku: {
    name: 'Standard_LRS'
  }
  kind: 'StorageV2'
  properties: {
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
    minimumTlsVersion: 'TLS1_2'
    allowSharedKeyAccess: allowSharedKeyAccess
    defaultToOAuthAuthentication: true
    accessTier: 'Cool'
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

resource container 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: containerName
  properties: {
    publicAccess: 'None'
  }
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
                '${containerName}/orders-backup-'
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
