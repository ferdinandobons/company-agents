// Check what the setup guide actually produces. No server or business account is used.
const assert = require('node:assert/strict')
const { execFileSync } = require('node:child_process')
const path = require('node:path')
const Ajv = require('ajv/dist/2020')
const addFormats = require('ajv-formats')

const ajv = new Ajv({ strict: false, allErrors: true })
addFormats(ajv)
const validate = ajv.compile(require('./schemas/poppy.schema.json'))
const sources = ['catalog.openapi', 'logistics.mcp', 'billing.views']
  .flatMap(file => ['--source', 'examples/' + file + '.json'])

const examples = [
  ['company.example', 'company.example', []],
  ['company.example', 'agent.company.example',
    ['--name', 'Example Supply', '--runtime-host', 'agent.company.example', ...sources]],
  ['agent.company.example', 'agent.company.example', sources],
  ['xn--bcher-kva.example', 'xn--bcher-kva.example', ['--name', 'Bücher']]
]

for (const [domain, service, flags] of examples) {
  const result = JSON.parse(execFileSync('./companyagents',
    ['plan', domain, ...flags],
    { cwd: path.join(__dirname, '..'), encoding: 'utf8' }))
  const preview = result.preview
  assert.ok(validate(preview), ajv.errorsText(validate.errors))
  assert.equal(preview.organization.domain, domain)
  assert.equal(result.discovery_url, 'https://' + domain + '/.well-known/ard.json')
  assert.equal(result.poppy_manifest_url, 'https://' + domain + '/.well-known/poppy.json')
  assert.equal(result.assistant_guide_url, 'https://' + service + '/agent')
  assert.equal(result.agent_card_url, 'https://' + domain + '/.well-known/agent-card.json')
  assert.equal(result.conversation_url, 'https://' + service + '/agent/message:send')
  assert.equal(preview.agent.protocols.length, 1)
  assert.equal(preview.agent.protocols[0].type, 'a2a')
  assert.equal(preview.agent.protocols[0].endpoint, 'https://' + service + '/agent')
  assert.equal(result.candidate_count, flags.includes('--source') ? 5 : 0)
  assert.equal(result.published, false)
  assert.equal(result.ready_for_traffic, false)
  assert.deepEqual(result.enabled_operations, [])
}

console.log('All four previews match the discovery schema and the expected addresses.')
