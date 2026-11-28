import {
  restoreExposableParameterControls,
  type ParameterFileFormat,
} from '../parameters/parameterFileFormat'
import type { ParameterTree } from '../types/parameterTypes'
import type { ParameterExposure } from '../types/nodeTypes'
import {
  loadParameterFile,
  saveParameterFile,
  type ParameterFileTarget,
} from '../parameters/parameterFileAccess'
import {
  saveNodeConfiguration,
  setNodeParameterExposures,
} from '../parameters/parameterNodeCanvas'
import { getNodes } from './nodes.svelte'
import { workflowService } from './workflowService.svelte'
import type {
  ParameterSource,
} from '../types/executionService'

import { getNodeData, isNodeInRegistry } from './registryStore.svelte'

type ParameterDocument = {
  nodeId: string
  parameters: ParameterTree
  edited: boolean
  saving: boolean
  exposures: ParameterExposure[]
}

export type BackendParameterTarget = {
  location: 'backend'
  targetType: string
  resourceId: string
}

type ParameterFileDocument = ParameterDocument & {
  kind: 'file'
  resolvedPath: string
  format: ParameterFileFormat
  target: ParameterFileTarget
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
}

export type ParameterNodeEditorOptions = {
  nodeId: string
  exposures?: ParameterExposure[]
  configurationExposable?: boolean
}

let document = $state<ParameterFileDocument | ResourceDocument | ConfigurationDocument | null>(
  null
)
let opening = $state(false)

export const parameterNodeEditorState = {
  get document() {
    return document
  },
  get isOpen() {
    return document !== null
  },
  get opening() {
    return opening
  },
  /**
   * Reads and parses a parameter file and makes it the open document, which
   * makes App show the editor in place of the canvas.
   *
   * @param target - Where the file lives.
   * @param options - Id of the node that opened the file and its current exposures (copied).
   * @returns Resolves once the document is open.
   * @throws If the file cannot be read or parsed; the previous document is kept.
   */
  async open(
    target: ParameterFileTarget | BackendParameterTarget,
    options: ParameterNodeEditorOptions
  ): Promise<void> {
    opening = true
    try {
      const draft = {
        kind: 'file' as const,
        nodeId: options.nodeId,
        edited: false,
        saving: false,
        exposures: (options.exposures ?? []).map((exposure) => ({
          ...exposure,
          path: [...exposure.path],
        })),
      }
      if (target.location === 'backend') {
        const result = await workflowService.readParameters(target.targetType, target.resourceId)
        document = { ...draft, kind: 'resource', writable: workflowService.operations.includes('write_parameters'), ...result }
      } else {
        document = { ...draft, target, ...(await loadParameterFile(target)) }
      }
    } finally {
      opening = false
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
      configurationExposable !== false &&
      typeof type === 'string' &&
      isNodeInRegistry(type)
        ? getNodeData(type).configuration
        : undefined
    document = {
      kind: 'configuration',
      name,
      nodeId,
      configurationExposable,
      parameters: structuredClone(
        template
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
      document.kind === 'configuration' ? 'configuration_exposures' : 'parameter_bindings'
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
        if (!document.writable) throw new Error('These parameters are read-only')
        const updated = await workflowService.writeParameters(document.source, { revision: document.revision }, $state.snapshot(document.parameters))
        document.revision = updated.revision
      } else if (document.kind === 'file') {
        await saveParameterFile(document.target, document.parameters, document.format)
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
