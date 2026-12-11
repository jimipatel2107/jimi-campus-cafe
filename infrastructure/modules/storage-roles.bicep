// Data-plane roles the Function App identity needs. No account keys are used.
//
// Primary account:
//   Blob Data Owner        - host storage (timer locks, leases) + backups + deployment package
//   Queue Data Contributor - cafe-orders / notify triggers and writes
//   Table Data Contributor - CafeOrders reads and writes
// DR account:
//   Blob Data Contributor  - nightly DR copy

@description('Principal ID of the Function App managed identity.')
param principalId string

param storageAccountName string
param drStorageAccountName string

var roles = {
  blobDataOwner: 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b'
  blobDataContributor: 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
  queueDataContributor: '974c5e8b-45b9-4653-ba55-5f855dd0fb88'
  tableDataContributor: '0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3'
}

var primaryRoleIds = [
  roles.blobDataOwner
  roles.queueDataContributor
  roles.tableDataContributor
]

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storageAccountName
}

resource drStorage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: drStorageAccountName
}

resource primaryAssignments 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for roleId in primaryRoleIds: {
    name: guid(storage.id, principalId, roleId)
    scope: storage
    properties: {
      principalId: principalId
      principalType: 'ServicePrincipal'
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleId)
    }
  }
]

resource drAssignment 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(drStorage.id, principalId, roles.blobDataContributor)
  scope: drStorage
  properties: {
    principalId: principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.blobDataContributor)
  }
}
