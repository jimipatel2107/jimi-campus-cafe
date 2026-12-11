param storageAccountName string = 'rgcampuscafebdf2'
param location string = 'canadacentral'

resource storageAccount 'Microsoft.Storage/storageAccounts@2023-05-01' = {
	name: storageAccountName
	location: location
	sku: {
		name: 'Standard_LRS'
	}
	kind: 'StorageV2'
	properties: {
		supportsHttpsTrafficOnly: true
		allowBlobPublicAccess: false
		minimumTlsVersion: 'TLS1_2'
	}
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
	parent: storageAccount
	name: 'default'
	properties: {
		deleteRetentionPolicy: {
			enabled: false
			allowPermanentDelete: false
		}
	}
}

resource backupContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
	parent: blobService
	name: 'campuscafe-backups'
	properties: {
		publicAccess: 'None'
		defaultEncryptionScope: '$account-encryption-key'
		denyEncryptionScopeOverride: false
	}
}
