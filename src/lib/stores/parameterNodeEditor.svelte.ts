import {
  isParameterTree,
  restoreExposableParameterControls,
} from '../parameters/parameterFileFormat'
import type { ParameterTree } from '../types/parameterTypes'
import type { ParameterExposure } from '../types/nodeTypes'
import {
  saveNodeConfiguration,
  setNodeParameterExposures,
} from '../parameters/parameterNodeCanvas'
import { getNodes } from './nodes.svelte'
import { workflowService } from './workflowService.svelte'
import type { ParameterSource } from '../types/executionService'

import { getNodeData, isNodeInRegistry } from './registryStore.svelte'

type ParameterDocument = {
  nodeId: string
  parameters: ParameterTree
  edited: boolean
  saving: boolean
  exposures: ParameterExposure[]
}

type ResourceDocument = ParameterDocument & {
  kind: 'resource'
  writable: boolean
  source: ParameterSource
  revision: string
}

type ConfigurationDocument = ParameterDocument & {
  kind: 'configuration'
  name: string
  configurationExposable?: boolean
  openSections: string[][]
}

export type ParameterNodeEditorOptions = {
  nodeId: string
  exposures?: ParameterExposure[]
  configurationExposable?: boolean
}

let document = $state<ResourceDocument | ConfigurationDocument | null>(null)

function openSections(tree: ParameterTree, path: string[] = []): string[][] {
  const entries = Object.entries(tree).filter(([key]) => key !== '__extra')
  if (entries.length === 0) return [path]
  return entries.flatMap(([key, child]) =>
    isParameterTree(child) ? openSections(child, [...path, key]) : []
  )
}

export const parameterNodeEditorState = {
  get document() {
    return document
  },
  get isOpen() {
    return document !== null
  },
  /**
   * Opens a parameter tree supplied by the backend for an existing resource.
   */
  async openResource(
    { targetType, resourceId }: { targetType: string; resourceId: string },
    { nodeId, exposures = [] }: ParameterNodeEditorOptions
  ): Promise<void> {
    const result = await workflowService.readParameters(targetType, resourceId)
    document = {
      kind: 'resource',
      nodeId,
      edited: false,
      saving: false,
      exposures: exposures.map((exposure) => ({
        ...exposure,
        path: [...exposure.path],
      })),
      writable: workflowService.operations.includes('write_parameters'),
      ...result,
    }
  },
  openConfiguration(
    name: string,
    parameters: ParameterTree,
    {
      nodeId,
      exposures = [],
      configurationExposable = false,
    }: ParameterNodeEditorOptions
  ): void {
    const type = getNodes().find((node) => node.id === nodeId)?.data.type
    const template =
      typeof type === 'string' && isNodeInRegistry(type)
        ? getNodeData(type).configuration
        : undefined
    document = {
      kind: 'configuration',
      name,
      nodeId,
      configurationExposable,
      openSections: template ? openSections(template) : [],
      parameters: structuredClone(
        configurationExposable && template
          ? restoreExposableParameterControls(template, parameters)
          : parameters
      ),
      exposures: structuredClone(exposures),
      edited: false,
      saving: false,
    }
  },
  updateExposures(exposures: ParameterExposure[]): void {
    if (!document) return
    document.exposures = exposures.map((exposure) => ({
      ...exposure,
      path: [...exposure.path],
    }))
    // Through the nodes store, which holds the graph level the editor was
    // opened from: the canvas is unmounted while the editor is open.
    setNodeParameterExposures(
      document.nodeId,
      $state.snapshot(document.exposures),
      document.kind === 'configuration'
        ? 'configuration_exposures'
        : 'parameter_bindings'
    )
  },
  replaceParameters(parameters: ParameterTree): void {
    if (!document) return
    document.parameters = parameters
    document.edited = true
  },
  markEdited(): void {
    if (document) document.edited = true
  },
  async save(): Promise<void> {
    if (!document) return
    document.saving = true
    try {
      if (document.kind === 'resource') {
        if (!document.writable)
          throw new Error('These parameters are read-only')
        const updated = await workflowService.writeParameters(
          document.source,
          { revision: document.revision },
          $state.snapshot(document.parameters)
        )
        document.revision = updated.revision
      } else {
        saveNodeConfiguration(
          document.nodeId,
          $state.snapshot(document.parameters)
        )
      }
      document.edited = false
    } finally {
      if (document) document.saving = false
    }
  },
  close(): void {
    document = null
  },
}
