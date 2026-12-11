// Blob Data Contributor on the DR account for the Function App identity (nightly DR copy).
// Deployed at the DR account's resource group, which may differ from the main one.

@description('Principal ID of the Function App managed identity.')
param principalId string

param drStorageAccountName string

var blobDataContributor = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'

resource drStorage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: drStorageAccountName
}

resource drAssignment 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(drStorage.id, principalId, blobDataContributor)
  scope: drStorage
  properties: {
    principalId: principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', blobDataContributor)
  }
}
