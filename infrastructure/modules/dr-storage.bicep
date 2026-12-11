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

output storageAccountId string = storageAccount.id
output storageAccountName string = storageAccount.name
