// Azure Communication Services + Email with a free Azure-managed sender domain.
// Replaces portal steps 1-4 in docs/SETUP-admin-auth-and-email.md (Part A).

@description('Email Communication Services resource name.')
param emailServiceName string

@description('Communication Services resource name.')
param communicationServiceName string

@description('Where ACS stores data at rest. Canada keeps data in-country.')
@allowed([
  'Africa'
  'Asia Pacific'
  'Australia'
  'Brazil'
  'Canada'
  'Europe'
  'France'
  'Germany'
  'India'
  'Japan'
  'Korea'
  'Norway'
  'Switzerland'
  'UAE'
  'UK'
  'United States'
])
param dataLocation string = 'Canada'

@description('Local part of the sender address. Azure-managed domains provide DoNotReply.')
param senderUsername string = 'DoNotReply'

param tags object = {}

resource emailService 'Microsoft.Communication/emailServices@2023-04-01' = {
  name: emailServiceName
  location: 'global'
  tags: tags
  properties: {
    dataLocation: dataLocation
  }
}

resource managedDomain 'Microsoft.Communication/emailServices/domains@2023-04-01' = {
  parent: emailService
  name: 'AzureManagedDomain'
  location: 'global'
  tags: tags
  properties: {
    domainManagement: 'AzureManaged'
    userEngagementTracking: 'Disabled'
  }
}

resource communicationService 'Microsoft.Communication/communicationServices@2023-04-01' = {
  name: communicationServiceName
  location: 'global'
  tags: tags
  properties: {
    dataLocation: dataLocation
    linkedDomains: [
      managedDomain.id
    ]
  }
}

output communicationServiceName string = communicationService.name
output communicationServiceId string = communicationService.id
output senderAddress string = '${senderUsername}@${managedDomain.properties.mailFromSenderDomain}'
