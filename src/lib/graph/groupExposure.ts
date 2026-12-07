import type { Connection, Edge, Node } from '@xyflow/svelte'
import type { GroupPortDirection, NodeDefinitions } from '../types/nodeTypes'
import { edgeHandle } from './handleIds'
import { isShareableGroupOutput, portId, type GroupExposure } from './networkNode'

/** Canvas-only preferences. The group serializes these as boundary bindings. */
type ExposedNode = Node & { data: { group_exposure?: Record<string, string> } }

export const directionFor = (handle: string): GroupPortDirection =>
  handle.startsWith('output-') || handle.startsWith('parameter-output-')
    ? 'outputs'
    : 'inputs'

/** An instance file keeps its identity when another declared file is removed. */
export function instanceFilePort(data: NodeDefinitions, direction: GroupPortDirection, port?: string) {
  const prefix = direction.slice(0, -1) + '-file-'
  if (!port?.startsWith(prefix)) return
  const files = direction === 'inputs'
    ? ('file_inputs' in data ? data.file_inputs : undefined)
    : ('file_outputs' in data ? data.file_outputs : undefined)
  return files?.[Number(port.slice(prefix.length)) - 1]
}

export function instanceFilePortKey(data: NodeDefinitions, direction: GroupPortDirection, handle: string) {
  return JSON.stringify(instanceFilePort(data, direction, portId(data, direction, handle)))
}

const exposureKey = (data: NodeDefinitions, handle: string) => {
  const direction = directionFor(handle)
  const file = instanceFilePortKey(data, direction, handle)
  return JSON.stringify([direction, file ?? portId(data, direction, handle)])
}

export const groupPortKey = (node: Node, handle: string) =>
  `${node.id}::${exposureKey(node.data as NodeDefinitions, handle)}`

export function getGroupExposure(node: Node, handle: string) {
  return (node as ExposedNode).data.group_exposure?.[
    exposureKey(node.data as NodeDefinitions, handle)
  ]
}

export function setGroupExposure(
  node: Node,
  handle: string,
  value: string | undefined
): Node {
  const group_exposure = { ...(node as ExposedNode).data.group_exposure }
  const key = exposureKey(node.data as NodeDefinitions, handle)
  if (value === undefined) delete group_exposure[key]
  else group_exposure[key] = value
  return { ...node, data: { ...node.data, group_exposure } }
}

export const connectionPorts = (connection: Connection | Edge) =>
  [
    [connection.source, edgeHandle(connection, 'source')],
    [connection.target, edgeHandle(connection, 'target')],
  ] as const

export function explicitGroupExposure(
  nodes: Node[],
  edges: Edge[]
): GroupExposure {
  const connected = new Set(
    edges.flatMap(connectionPorts).map(([id, handle]) => `${id}::${handle}`)
  )
  const exposed: GroupExposure = new Map()
  for (const node of nodes) {
    const data = node.data as NodeDefinitions
    const marks = (node as ExposedNode).data.group_exposure
    for (const [encoded, id] of Object.entries(marks ?? {})) {
      const [direction, named] = JSON.parse(encoded) as [
        GroupPortDirection,
        string,
      ]
      const prefix = direction.slice(0, -1)
      const handle = named.startsWith('parameter-')
        ? named
        : data[direction]
            .map((_, i) => `${prefix}-${i}`)
            .find((candidate) => exposureKey(data, candidate) === encoded)
      if (handle && (!connected.has(`${node.id}::${handle}`) || isShareableGroupOutput(data, handle)))
        exposed.set(`${node.id}::${handle}`, id)
    }
  }
  return exposed
}

export function clearConnectedExposures(
  nodes: Node[],
  connection: Connection | Edge
): Node[] {
  return nodes.map((node) =>
    connectionPorts(connection).reduce(
      (current, [id, handle]) =>
        id === current.id && getGroupExposure(current, handle) !== undefined &&
          !isShareableGroupOutput(current.data as NodeDefinitions, handle)
          ? setGroupExposure(current, handle, undefined)
          : current,
      node
    )
  )
}
