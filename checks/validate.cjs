// Local examples only. Node resolves the dependencies from the caller's environment.
const fs = require('node:fs')
const path = require('node:path')
const crypto = require('node:crypto')
const assert = require('node:assert/strict')
const Ajv = require('ajv/dist/2020')
const addFormats = require('ajv-formats')
const ids = require('./schema-git.json')
const agent = require('./poppy.json')
const control = require('./two-entries.json')
const messages = require('./messages.json')
const tasks = require('./tasks.json')
const feedback = require('./feedback.json')

const ajv = new Ajv({ strict: false, allErrors: true, validateFormats: true })
addFormats(ajv)
const dir = process.argv[2] || path.join(__dirname, 'schemas')
for (const [file, sha] of Object.entries(ids)) {
  const buf = fs.readFileSync(path.join(dir, file))
  const gitId = crypto.createHash('sha1').update('blob ' + buf.length + '\0').update(buf).digest('hex')
  assert.equal(gitId, sha, file + ' differs from the reference file')
  ajv.addSchema(JSON.parse(buf))
}

const discoverySchema = 'poppy.schema.json'
const messageSchema = 'message.schema.json'
const taskSchema = 'tasks.schema.json'
const feedbackSchema = 'feedback-report.schema.json'
const results = []

function test(label, schema, value, expected) {
  const accepted = ajv.validate(schema, value)
  assert.equal(accepted, expected, label + ' — ' + JSON.stringify(ajv.errors))
  results.push({ example: label, schema, accepted })
}

function variant(original, change) {
  const copy = structuredClone(original)
  change(copy)
  return copy
}

test('One conversation endpoint and MCP', discoverySchema, agent, true)
test('Protocol control only — two conversation endpoints and MCP', discoverySchema, control, true)
messages.forEach((value, i) => test('Message ' + (i + 1), messageSchema, value, true))
test('Missing domain', discoverySchema, variant(agent, v => delete v.organization.domain), false)
test('Unencrypted HTTP endpoint', discoverySchema,
     variant(control, v => { v.agent.protocols[1].endpoint = 'http://company.example/test' }), false)
test('Missing author', messageSchema, variant(messages[0], v => delete v.author), false)
test('Proposal without an expiry time', messageSchema,
     variant(messages[1], v => delete v.extensions.operations.operation.expires_at), false)
test('Approval without a revision', messageSchema,
     variant(messages[2], v => delete v.extensions.operations.approval.revision), false)
test('Agent approval with a human tap as the input type', messageSchema,
     variant(messages[2], v => { v.extensions.operations.approval.approver = 'agent' }), false)

// These counterexamples pass schema validation. An application must check their meaning.
test('Counterexample 1 — approval for a different revision', messageSchema,
     variant(messages[2], v => { v.extensions.operations.approval.revision = 'r_outdated' }), true)
test('Counterexample 2 — empty commercial terms', messageSchema,
     variant(messages[1], v => { v.extensions.operations.operation.terms = {} }), true)
test('Excluded tasks and feedback endpoint', taskSchema, tasks, true)
test('Feedback about an unsupported task', feedbackSchema, feedback, true)
test('Unencrypted HTTP feedback endpoint', taskSchema,
     variant(tasks, v => { v.feedback.endpoint = 'http://company.example/feedback' }), false)
test('Missing description', feedbackSchema, variant(feedback, v => delete v.description), false)
test('Task over the 200-character limit', feedbackSchema,
     variant(feedback, v => { v.task = 'a'.repeat(201) }), false)
test('Counterexample 3 — identifying reference in feedback', feedbackSchema,
     variant(feedback, v => { v.description += ' Sample rental N-74.' }), true)

console.log(JSON.stringify({
  schemas_loaded: Object.keys(ids).length,
  checks: results.length,
  cases: results
}, null, 2))
