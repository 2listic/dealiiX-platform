/**
 * Connection validation for the flow canvas.
 * Enforces that edges only form when source output type matches target input type.
 * Results are cached per connection key to avoid redundant type lookups during
 * rapid drag events.
 */

import type { Connection, Edge, Node } from '@xyflow/svelte'
import { getNodesSnapshot, getEdgesSnapshot } from '../stores/nodes.svelte'
import {
  getInputTypeAndName,
  getOutputTypeAndName,
  resolveInputArgument,
  resolveOutputTypeCandidates,
} from './canvasNodeUtils'
import {
  ConnectionType,
  isOverloadNodeDefinition,
  isTypeCompatible,
  NodeType,
  ORCHESTRATOR_FILE_NODES,
  Type,
  TypeField,
} from '../types/nodeTypes'
import type { NodeDefinitions } from '../types/nodeTypes'
import { edgeHandle, handleIdToIndex, parameterHandlePath } from './handleIds'
import {
  getNetworkNodeDefinition,
  getNodeData,
  isNodeInNetworkNodes,
} from '../stores/registryStore.svelte'
import { isSubnetworkParameterOutput } from './subnetworkParameterPorts'
import { resolveOverloadGraph } from '../registry/overloadResolution'
import { isConfigurationInput } from '../parameters/parameterPorts'

let connectionCache = new Map<string, boolean>()

const isValidConnection = (connection: Connection | Edge): boolean => {
  // Create a cache key from the connection
  const cacheKey = `${connection.source}-${connection.sourceHandle}-${connection.target}-${connection.targetHandle}`
  // Return cached result if available
  if (connectionCache.has(cacheKey)) {
    console.log('cache hit')
    return connectionCache.get(cacheKey) as boolean
  }
  console.log('connection', connection)

  // Get the current nodes and edges
  const nodes = getNodesSnapshot() as Node<NodeDefinitions>[]
  const edges = getEdgesSnapshot() as Edge[]
  console.log('nodes', nodes)
  console.log('edges', edges)

  const targetNode = nodes.find((node) => node.id === connection.target)
  if (!targetNode) {
    connectionCache.set(cacheKey, false)
    return false
  }

  // A stage's file input accepts multiple declarations. Each file has one producer.
  if (
    isTargetHandleConnected(
      edges,
      connection.target,
      connection.targetHandle as string
    ) &&
    (!acceptsMultipleFiles(targetNode, connection.targetHandle as string) ||
      edges.some(
        (edge) =>
          edge.target === connection.target &&
          edge.targetHandle === connection.targetHandle &&
          edge.source === connection.source &&
          edge.sourceHandle === connection.sourceHandle
      ))
  ) {
    console.warn(
      `Handle ${connection.targetHandle} on node ${connection.target} already connected`
    )
    connectionCache.set(cacheKey, false) // Cache the result
    return false
  }

  // Check if the source node value is valid
  const sourceNode = nodes.find((node) => node.id === connection.source)
  if (!sourceNode?.data.is_valid) {
    console.warn(`Source node ${connection.source} is not valid`)
    connectionCache.set(cacheKey, false)
    return false
  }

  // Resolve the expected input type and the source's output type
  const targetHandle = connection.targetHandle as string
  const sourceHandle = connection.sourceHandle as string
  const targetParameter = parameterHandlePath(targetHandle)
  const sourceParameter = parameterHandlePath(sourceHandle)
  const outputArgument =
    sourceNode.data.arguments?.[
      sourceNode.data.outputs?.[handleIdToIndex(sourceHandle)] ?? -1
    ]
  if (
    outputArgument?.configuration_path &&
    targetParameter?.direction !== 'input'
  ) {
    connectionCache.set(cacheKey, false)
    return false
  }

  // Exposed parameter inputs are evaluated before execution. A computed
  // backend/subnetwork output cannot provide their value at that point; only
  // a scalar literal or another parameter-file output, possibly through
  // subnetwork boundaries, is frontend-resolvable.
  if (
    targetParameter?.direction === 'input' &&
    !sourceParameter &&
    !outputArgument?.configuration_path &&
    sourceNode.data.node_type !== NodeType.ELEMENTARY_CONSTRUCTOR &&
    sourceNode.data.node_type !== NodeType.PRIMITIVE &&
    !isCanvasSubnetworkParameterOutput(sourceNode, sourceHandle)
  ) {
    connectionCache.set(cacheKey, false)
    return false
  }

  if (
    isOverloadNodeDefinition(sourceNode.data) ||
    isOverloadNodeDefinition(targetNode.data)
  ) {
    const proposedEdge: Edge = {
      id: cacheKey,
      source: connection.source,
      sourceHandle: connection.sourceHandle as string,
      target: connection.target,
      targetHandle: connection.targetHandle as string,
    }
    const resolution = resolveOverloadGraph(nodes, [...edges, proposedEdge])
    const hasEmptyCandidates = Object.values(
      resolution.candidatesByNodeId
    ).some((candidates) => candidates.length === 0)
    const hasInvalidProposedEdge = resolution.edgeIssues.some(
      (issue) => issue.edge.id === cacheKey
    )
    const isValid = !hasEmptyCandidates && !hasInvalidProposedEdge
    connectionCache.set(cacheKey, isValid)
    return isValid
  }

  const expectedInputType = getInputTypeAndName(
    targetNode,
    targetHandle
  )?.connectionType
  const sourceTypes = canvasOutputTypeCandidates(
    sourceNode.id,
    sourceHandle,
    nodes,
    edges
  )
  const sourceType = sourceTypes[0]

  console.log(
    `Handle ${
      connection.targetHandle
    } expects ${expectedInputType?.toString()}, source provides ${sourceType?.toString()}`
  )
  const exact = isConfigurationInput(targetNode.data, targetHandle)
  const isValid = sourceTypes.some((type) =>
    exact
      ? type === expectedInputType
      : isTypeCompatible(type, expectedInputType)
  )
  console.log('connection is valid?', isValid)
  connectionCache.set(cacheKey, isValid) // Cache the result
  return isValid
}

const clearConnectionCache = () => connectionCache.clear()

/**
 * Resolves the concrete types available at a canvas output, following an
 * already-connected upstream edge for pass-through arguments.
 *
 * @param nodeId - ID of the node owning the output.
 * @param handleId - Output handle ID.
 * @param nodes - Current canvas nodes.
 * @param edges - Current canvas edges.
 * @param resolving - Outputs currently being resolved, used to stop cycles.
 * @returns Unique output types available at the handle.
 */
export const canvasOutputTypeCandidates = (
  nodeId: string,
  handleId: string,
  nodes: Node<NodeDefinitions>[],
  edges: Edge[],
  resolving = new Set<string>()
): string[] => {
  const node = nodes.find((candidate) => candidate.id === nodeId)
  if (!node) return []

  const parameter = parameterHandlePath(handleId)
  if (parameter?.direction === 'output') {
    const outputType = getOutputTypeAndName(node, handleId)?.connectionType
    return outputType ? [outputType] : []
  }

  const handleIndex = handleIdToIndex(handleId)
  if (Number.isNaN(handleIndex)) return []

  const outputIndex = node.data.outputs?.[handleIndex]
  if (outputIndex == null) return []

  const key = `${nodeId}:${handleIndex}`
  if (resolving.has(key)) {
    return resolveOutputTypeCandidates(node.data, handleIndex)
  }

  let upstreamTypes: string[] = []
  const argument =
    outputIndex === -1 ? null : node.data.arguments?.[outputIndex]
  if (argument?.connection_type === ConnectionType.PASSTHROUGH) {
    const inputIndex = node.data.inputs?.indexOf(outputIndex) ?? -1
    const upstream = edges.find(
      (edge) =>
        edge.target === nodeId &&
        edgeHandle(edge, 'target') === `input-${inputIndex}`
    )
    if (upstream) {
      upstreamTypes = canvasOutputTypeCandidates(
        upstream.source,
        edgeHandle(upstream, 'source'),
        nodes,
        edges,
        new Set(resolving).add(key)
      )
    }
  }

  return resolveOutputTypeCandidates(node.data, handleIndex, upstreamTypes)
}

/** Whether a subnetwork's output on the canvas stands for a parameter output inside it. */
const isCanvasSubnetworkParameterOutput = (
  node: Node<NodeDefinitions>,
  handle: string
): boolean => {
  // Canvas subnetwork nodes carry no content; it lives in the registry.
  const name = node.data.node_type === NodeType.NETWORK ? node.data.name : null
  if (!name || !isNodeInNetworkNodes(name)) return false
  return isSubnetworkParameterOutput(
    getNetworkNodeDefinition(name),
    handle,
    getNodeData
  )
}

const isTargetHandleConnected = (
  edges: Edge[],
  nodeId: string,
  handleId: string
): boolean =>
  edges.some((e) => e.target === nodeId && e.targetHandle === handleId)

/**
 * Checks whether the port accepts multiple file declarations.
 * @param node - Canvas node declaring the port.
 * @param handle - Input handle id.
 * @returns True for an orchestrator stage's file input.
 */
export const acceptsMultipleFiles = (node: Node, handle: string): boolean =>
  resolveInputArgument(node.data as NodeDefinitions, handleIdToIndex(handle))
    ?.multiple === true ||
  (typeof node.data.type === 'string' &&
    !ORCHESTRATOR_FILE_NODES.has(node.data.type) &&
    node.data.type !== TypeField.ORCHESTRATOR_TRANSFER &&
    getInputTypeAndName(node, handle)?.connectionType ===
      Type.ORCHESTRATOR_FILE)

export { isValidConnection, clearConnectionCache, isTargetHandleConnected }
