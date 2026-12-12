const assert = require('node:assert/strict')
const { spawnSync } = require('node:child_process')
const { mkdtempSync, readFileSync, rmSync, writeFileSync } = require('node:fs')
const { tmpdir } = require('node:os')
const { join } = require('node:path')
const { leaf } = require('./definitions.cjs')
const { ajv, validator } = require('./schemas.cjs')

const read = (path) => JSON.parse(readFileSync(path, 'utf8'))
const write = (path, value) => writeFileSync(path, JSON.stringify(value))
const coveredSchemas = new Set()
const validates = (schema, document, fragment) => {
  const validate = validator(schema, fragment)
  assert.ok(validate(document), ajv.errorsText(validate.errors))
  coveredSchemas.add(schema)
}
// Keep the expected minimum independent of the schema under test.
const config = ['configuration_digest']
const graph = [...config, 'registry_digest', 'network']
const run = ['run_id']
const location = [...config, 'location_id']
const documentFields = [...location, 'workflow_name']
const resource = [...config, 'target_type', 'resource_id']
const mandatory = {
  describe: [],
  configure: [...config, 'configuration'],
  validate: graph,
  submit: graph,
  status: run,
  pause: run,
  resume: run,
  cancel: run,
  logs: run,
  outputs: run,
  replay: run,
  artifact: [...run, 'name', 'offset'],
  migrate: ['document'],
  list_workflows: location,
  read_workflow: documentFields,
  write_workflow: [...documentFields, 'expected_revision', 'network'],
  resolve_files: [...config, 'target_type', 'connections'],
  read_parameters: resource,
  write_parameters: [...resource, 'parameters', 'expected_revision'],
}
const success = new Set()

function fixture(t, { now } = {}) {
  const directory = mkdtempSync(join(tmpdir(), 'dealiix-wire-'))
  t.after(() => rmSync(directory, { recursive: true, force: true }))
  const profile = join(directory, 'backend.config.json')
  write(profile, {
    backend: { id: 'mock' },
    configuration: {
      Greeting: leaf('hello'),
    },
  })
  const send = (request) => {
    const args = now
      ? [
          '-e',
          'require(process.argv[1]).exchange(process.argv[2], { now: () => Number(process.argv[3]) })',
          join(__dirname, 'exchange.cjs'),
          profile,
          String(now()),
        ]
      : [join(__dirname, 'backend.cjs'), '--configuration', profile, 'exchange']
    const child = spawnSync(process.execPath, args, {
      input: JSON.stringify(request),
      encoding: 'utf8',
      timeout: 10000,
    })
    assert.equal(child.error, undefined)
    assert.equal(child.status, 0, child.stderr)
    const response = JSON.parse(child.stdout)
    validates('execution-service', response, '#/$defs/response')
    if (response.operation) assert.equal(response.operation, request.operation)
    if ('result' in response) {
      validates('execution-service', request, '#/$defs/request')
      if (!success.has(response.operation)) {
        // Mutate an actual successful exchange. A permissive schema must fail CI.
        const acceptsRequest = validator('execution-service', '#/$defs/request')
        const acceptsResponse = validator(
          'execution-service',
          '#/$defs/response'
        )
        const { operation } = request
        for (const key of ['version', 'operation', ...mandatory[operation]]) {
          const invalid = { ...request }
          delete invalid[key]
          assert.equal(
            acceptsRequest(invalid),
            false,
            operation + ' missing ' + key
          )
        }
        assert.equal(
          acceptsRequest({ ...request, unexpected: true }),
          false,
          operation
        )
        assert.equal(
          acceptsResponse({ ...response, result: null }),
          false,
          operation
        )
        assert.equal(
          acceptsResponse({
            ...response,
            error: { code: 'oops', message: 'failure' },
          }),
          false,
          operation
        )
        success.add(operation)
      }
    }
    return response
  }
  const call = (operation, args) => send({ version: 1, operation, ...args })
  const result = (operation, args) => {
    const response = call(operation, args)
    assert.ok('result' in response, JSON.stringify(response))
    return response.result
  }
  const rejection = (operation, args, code) => {
    const response = call(operation, args)
    assert.equal(response.error?.code, code, JSON.stringify(response))
    return response.error
  }
  return { call, result, rejection, send, profile }
}

const revision = ({
  __backend: { configuration_digest, registry_digest },
}) => ({
  configuration_digest,
  registry_digest,
})
module.exports = {
  fixture,
  read,
  write,
  revision,
  validates,
  coveredSchemas,
  success,
}
