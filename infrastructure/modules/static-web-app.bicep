// Static Web App that hosts ./frontend.
// Not linked to GitHub here: the existing workflow deploys with the SWA deployment token,
// so no GitHub token has to be passed into the deployment.

@description('Static Web App name.')
param name string

@description('Static Web Apps only run in a few regions. Canada is not one of them.')
@allowed([
  'centralus'
  'eastus2'
  'westus2'
  'westeurope'
  'eastasia'
])
param location string

@description('Free is enough for the built-in Microsoft sign-in used by staticwebapp.config.json.')
@allowed([
  'Free'
  'Standard'
])
param sku string = 'Free'

param tags object = {}

resource staticSite 'Microsoft.Web/staticSites@2023-12-01' = {
  name: name
  location: location
  tags: tags
  sku: {
    name: sku
    tier: sku
  }
  properties: {
    stagingEnvironmentPolicy: 'Enabled'
    allowConfigFileUpdates: true
  }
}

output name string = staticSite.name
output defaultHostname string = staticSite.properties.defaultHostname
output url string = 'https://${staticSite.properties.defaultHostname}'
