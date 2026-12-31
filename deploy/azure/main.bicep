// Emulator-validated only: this Bicep describes Azure Container Apps parity and is validated
// against the local floci-az emulator, never a real Azure subscription or deployment.

@description('Azure region label. Emulator-validated only: no real Azure deployment is claimed.')
@allowed([
  'westeurope'
  'eastus'
])
param location string = 'westeurope'

@description('Resource name prefix for the Container Apps environment and app.')
@minLength(3)
@maxLength(24)
param namePrefix string = 'attest-demo'

@description('Demo image. Defaults to the local image tag built from deploy/cloudrun/Dockerfile.')
param image string = 'attest-demo:local'

@description('Keep hosted narration disabled by default for zero model spend.')
param llmEnabled bool = false

param llmBaseUrl string = 'https://generativelanguage.googleapis.com/v1beta/openai'
param llmModel string = 'gemini-2.5-flash'
param llmMaxTokensPerRun int = 6000
param llmMaxTokensPerDay int = 30000

@secure()
@description('Optional hosted inference key. Empty keeps the deterministic stub; never store a real value in the repo.')
param llmApiKey string = ''

var environmentName = '${namePrefix}-env'
var hasLlmApiKey = !empty(llmApiKey)
var appSecrets = hasLlmApiKey
  ? [
      {
        name: 'llm-api-key'
        value: llmApiKey
      }
    ]
  : []
var baseEnv = [
  {
    name: 'PORT'
    value: '8080'
  }
  {
    name: 'ATTEST_SCENARIO'
    value: '/app/scenarios/demo-bank-cv-screening'
  }
  {
    name: 'ATTEST_RULES'
    value: '/app/rules'
  }
  {
    name: 'ATTEST_LEDGER'
    value: '/app/data/ledger.jsonl'
  }
  {
    name: 'LLM_ENABLED'
    value: llmEnabled ? 'true' : 'false'
  }
  {
    name: 'LLM_BASE_URL'
    value: llmBaseUrl
  }
  {
    name: 'LLM_MODEL'
    value: llmModel
  }
  {
    name: 'LLM_MAX_TOKENS_PER_RUN'
    value: string(llmMaxTokensPerRun)
  }
  {
    name: 'LLM_MAX_TOKENS_PER_DAY'
    value: string(llmMaxTokensPerDay)
  }
  {
    name: 'LLM_USAGE_FILE'
    value: '/tmp/llm_usage.json'
  }
]
var llmKeyEnv = hasLlmApiKey
  ? [
      {
        name: 'LLM_API_KEY'
        secretRef: 'llm-api-key'
      }
    ]
  : []

resource managedEnvironment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: environmentName
  location: location
  properties: {}
}

resource containerApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: namePrefix
  location: location
  properties: {
    managedEnvironmentId: managedEnvironment.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8080
      }
      secrets: appSecrets
    }
    template: {
      containers: [
        {
          name: 'attest-demo'
          image: image
          env: concat(baseEnv, llmKeyEnv)
          resources: {
            cpu: json('1.0')
            memory: '512Mi'
          }
          probes: [
            {
              type: 'Readiness'
              httpGet: {
                path: '/health'
                port: 8080
                scheme: 'HTTP'
              }
              initialDelaySeconds: 3
              periodSeconds: 10
              timeoutSeconds: 3
              failureThreshold: 3
            }
            {
              type: 'Liveness'
              httpGet: {
                path: '/health'
                port: 8080
                scheme: 'HTTP'
              }
              initialDelaySeconds: 5
              periodSeconds: 20
              timeoutSeconds: 3
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: {
        minReplicas: 0
        maxReplicas: 1
      }
    }
  }
}

output appName string = containerApp.name
output environmentName string = managedEnvironment.name
output appId string = containerApp.id
output environmentId string = managedEnvironment.id
output fqdn string = containerApp.properties.configuration.ingress.fqdn
