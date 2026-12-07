import { expect, it } from 'vitest'
import type { Node } from '@xyflow/svelte'
import { graphStackState } from '../stores/graphStack.svelte'
import { setEdges, setNodes } from '../stores/nodes.svelte'
import { generatorFiles } from './parameterGenerator'

it('resolves a parameter destination across the boundaries of two sibling groups', () => {
  const box = (id: string, data: Node['data']): Node => ({
    id,
    data,
    position: { x: 0, y: 0 },
  })
  const field = (value: string) => ({
    value,
    default_value: value,
    pattern_description: '[Anything]',
  })
  const generator = box('1', {
    stable_id: 'generator',
    arguments: [{ name: 'Parameter file', port_id: 'out' }],
    inputs: [],
    outputs: [0],
  })
  const file = {
    type: 'File',
    stable_id: 'file',
    configuration: { path: field('case.prm'), location: field('workdir') },
  }
  const producer = box('2', {
    arguments: [{ name: 'settings' }],
    outputs: [0],
    inputs: [],
    group_ports: { inputs: [], outputs: ['settings'] },
    group_bindings: {
      inputs: [],
      outputs: [{ node: 'generator', port: 'out' }],
    },
  })
  const destination = box('3', {
    group_ports: { inputs: ['receive'], outputs: [] },
    group_bindings: {
      inputs: [{ node: 'file', port: 'Produced by' }],
      outputs: [],
    },
    value: { workflow: { nodes: { '0': file } } },
  })
  graphStackState.reset()
  try {
    setNodes([producer, destination])
    setEdges([{ id: 'edge', source: '2', target: '3' }])
    graphStackState.syncCurrent()
    graphStackState.pushContext({
      label: 'Producer',
      originalName: null,
      parentNodeId: '2',
      current: { nodes: [], edges: [] },
      past: [],
      future: [],
    })
    setNodes([generator])
    setEdges([])
    expect(
      generatorFiles('1', {
        template_port: 'template',
        output_port: 'out',
        default_filename: 'parameters.json',
        defaults: {},
      }).destination
    ).toBe('{workdir}/case.prm')
  } finally {
    graphStackState.reset()
    setNodes([])
    setEdges([])
  }
})
