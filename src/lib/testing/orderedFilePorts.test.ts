import { expect, it } from 'vitest'
import { openWorkflow, saveWorkflow } from '../../../protocol/workflow.mjs'
import type { SavedWorkflow } from '../types/executionService'
import { isSubGraphNodeDefinition } from '../types/nodeTypes'

it('round-trips numbered Python file ports through a group boundary', () => {
  const file = 'orchestrator::RemoteFile'
  const stage = 'orchestrator::Python'
  const fileType = 'orchestrator::file'
  const ports = {
    [file]: {
      inputs: {},
      outputs: { 'Read by': { name: 'Read by', type: fileType } },
    },
    [stage]: {
      inputs: { 'Input files': { name: 'Input file', type: fileType, max_connections: null } },
      outputs: {},
    },
  }
  const registry = {
    __backend: { id: 'orchestrator' },
    [file]: { type: file, ...ports[file] },
    [stage]: { type: stage, ...ports[stage] },
  }
  const bindings = {
    first: { node: '0', port: 'input-file-1' },
    second: { node: '0', port: 'input-file-2' },
  }
  const document: SavedWorkflow = {
    version: 1,
    registry: 'orchestrator',
    registries: { orchestrator: ports },
    workflow: {
      nodes: {
        '0': { kind: 'registered', type: file },
        '1': { kind: 'registered', type: file },
        '2': {
          kind: 'group',
          inputs: bindings,
          outputs: {},
          workflow: {
            nodes: { '0': { kind: 'registered', type: stage, file_inputs: ['z.csv', 'a.csv'] } },
            edges: {},
          },
        },
      },
      edges: {
        '0': { source: { node: '0', port: 'Read by' }, target: { node: '2', port: 'first' } },
        '1': { source: { node: '1', port: 'Read by' }, target: { node: '2', port: 'second' } },
      },
    },
  }
  const { network } = openWorkflow(document, registry, true)
  const group = network.workflow.nodes['2']
  if (!isSubGraphNodeDefinition(group)) throw new Error('Expected a group')
  expect(group.inputs.map((i) => group.arguments[i].name)).toEqual([
    'Input file 1 · z.csv',
    'Input file 2 · a.csv',
  ])
  expect(saveWorkflow(network, registry).workflow).toMatchObject(document.workflow)
})

it('round-trips the numbered mesh input of a delegated CORAL stage', () => {
  const stage = 'orchestrator::CoralImmersX'
  const childScope = JSON.stringify(['orchestrator', stage])
  const file = 'orchestrator::RemoteFile'
  const fileType = 'orchestrator::file'
  const ports = {
    [stage]: {
      inputs: { 'Input files': { name: 'Input files', type: fileType, max_connections: null } },
      outputs: {},
    },
    [file]: { inputs: {}, outputs: { 'Read by': { name: 'Read by', type: fileType } } },
  }
  const registry = {
    __backend: { id: 'orchestrator' },
    [stage]: {
      ...ports[stage], type: stage, node_type: 'network',
      value: { registry: { __backend: { id: 'coral', plugin: 'immersx' } } },
    },
    [file]: { type: file, ...ports[file] },
  }
  const document: SavedWorkflow = {
    version: 1,
    registry: 'orchestrator',
    registries: { orchestrator: ports, [childScope]: {} },
    workflow: {
      nodes: {
        '0': { kind: 'registered', type: file },
        '1': {
          kind: 'delegated', type: stage, registry: childScope,
          file_inputs: ['bulk-grid.vtk'], workflow: { nodes: {}, edges: {} },
        },
      },
      edges: {
        '0': { source: { node: '0', port: 'Read by' }, target: { node: '1', port: 'input-file-1' } },
      },
    },
  }

  const { network } = openWorkflow(document, registry, true)
  const node = network.workflow.nodes['1']
  if (!isSubGraphNodeDefinition(node)) throw new Error('Expected a delegated stage')
  expect(node.inputs.map((i) => node.arguments[i].name)).toEqual([
    'Input file 1 · bulk-grid.vtk',
  ])
  expect(saveWorkflow(network, registry).workflow).toMatchObject(document.workflow)
})
