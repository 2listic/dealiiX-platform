import {
  explicitFilePorts,
  instanceFileName,
} from '../../../protocol/dynamicPorts.mjs'
import { fileConnections } from '../graph/fileConnections'
import {
  isParameterTree,
  restoreExposableParameterControls,
} from '../parameters/parameterFileFormat'
import type { ParameterTree } from '../types/parameterTypes'
import {
  type DynamicPorts,
  type InstanceFilePorts,
  type NodeDefinitions,
  type ParameterExposure,
  type RunCondition,
} from '../types/nodeTypes'
import { withInstanceFilePorts } from '../../../protocol/workflow.mjs'
import {
  saveNodeConfiguration,
  saveSelectionValue,
  setNodeParameterExposures,
} from '../parameters/parameterNodeCanvas'
import { getNodes } from './nodes.svelte'
import { workflowService } from './workflowService.svelte'
import type { ParameterSource } from '../types/executionService'

import { getNodeData, isNodeInRegistry } from './registryStore.svelte'

import {
  conditionFields,
  validateRunCondition,
} from '../parameters/runCondition'
import {
  validateSelection,
  type SelectionValue,
} from '../parameters/selectionValue'

import {
  explicitParameters,
  inheritedParameters,
} from '../parameters/parameterGenerator'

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
  runWhen?: RunCondition | null
  generator?: {
    destination: string
    defaults: ParameterTree
    overrides: ParameterTree
    notice: string
    loading: boolean
  }
  selection?: SelectionValue
  configurationExposable?: boolean
  openSections: string[][]
  filePorts?: InstanceFilePorts
  dynamicPorts?: DynamicPorts
  requiredInputs?: string[]
  editedFilePorts?: boolean
  pendingExposures?: boolean
}

export type FilePortField = 'file_inputs' | 'file_outputs'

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
  openSelection(
    name: string,
    nodeId: string,
    choices: string[],
    value: string
  ): void {
    document = {
      kind: 'configuration',
      name,
      nodeId,
      selection: { choices, value },
      parameters: {},
      openSections: [],
      exposures: [],
      edited: false,
      saving: false,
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
    const node = getNodes().find((node) => node.id === nodeId)?.data as
      | NodeDefinitions
      | undefined
    const type = node?.type
    const registered =
      typeof type === 'string' && isNodeInRegistry(type)
        ? getNodeData(type)
        : undefined
    const template = registered?.configuration
    const dynamicPorts = registered?.dynamic_ports
    const generator =
      registered && 'parameter_file' in registered
        ? registered.parameter_file
        : undefined
    const filePorts: InstanceFilePorts | undefined = dynamicPorts && {}
    for (const side of ['inputs', 'outputs'] as const) {
      if (!filePorts || !dynamicPorts?.[side]) continue
      const field = `file_${side}` as const
      const entries =
        node && field in node ? (node as InstanceFilePorts)[field] : undefined
      filePorts[field] = $state.snapshot(entries ?? registered?.[field] ?? [])
    }
    document = {
      kind: 'configuration',
      name,
      nodeId,
      configurationExposable,
      runWhen:
        node && 'run_when' in node && node.run_when
          ? $state.snapshot(node.run_when)
          : registered?.supports_run_when
            ? null
            : undefined,
      filePorts,
      dynamicPorts,
      requiredInputs: registered?.file_inputs?.map(instanceFileName),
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
    if (generator && node) {
      const connections = fileConnections(nodeId, node, {
        inputs: [generator.template_port],
        outputs: [generator.output_port],
      })
      const hasTemplate = connections.inputs[generator.template_port].length > 0
      const overrides = parameters.parameters
      const defaults = hasTemplate ? {} : $state.snapshot(generator.defaults)
      const view = document
      const canResolve = workflowService.operations.includes('resolve_files')
      view.generator = {
        defaults,
        overrides: isParameterTree(overrides) ? overrides : {},
        destination: '',
        loading: canResolve,
        notice:
          !canResolve && hasTemplate
            ? 'Template preview unavailable. Edit explicit overrides here.'
            : '',
      }
      view.parameters.parameters = inheritedParameters(
        defaults,
        view.generator.overrides
      )
      if (canResolve) {
        void workflowService
          .resolveFiles(node.type, connections)
          .then((result) => {
            if (document !== view || !view.generator || !result) return
            view.generator.destination = result.destination ?? ''
            if (result.template && 'parameters' in result.template) {
              view.generator.defaults = result.template.parameters
              view.parameters.parameters = inheritedParameters(
                result.template.parameters,
                view.generator.overrides
              )
            } else if (result.template)
              view.generator.notice = result.template.notice
          })
          .catch((error) => {
            if (document === view && view.generator)
              view.generator.notice = String(error)
          })
          .finally(() => {
            if (document === view && view.generator)
              view.generator.loading = false
          })
      }
    }
  },
  updateExposures(
    exposures: ParameterExposure[],
    withParameterEdit = false
  ): void {
    if (!document) return
    document.exposures = exposures.map((exposure) => ({
      ...exposure,
      path: [...exposure.path],
    }))
    // A user-defined selection port and its configuration leaf must be saved together.
    if (
      document.kind === 'configuration' &&
      (withParameterEdit || document.pendingExposures)
    ) {
      document.pendingExposures = true
      document.edited = true
      return
    }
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
  addFilePort(field: FilePortField, id: string): void {
    if (document?.kind !== 'configuration' || !document.filePorts) return
    const ports = document.filePorts[field]
    if (!ports) return
    const side = field === 'file_inputs' ? 'inputs' : 'outputs'
    const family = document.dynamicPorts?.[side]
    if (!family || (family.actions && !family.actions.includes('add'))) return
    const binding = family.binding
    if (!id.trim()) throw new Error('Enter a port name.')
    if (binding === 'alias' && !/^[A-Za-z_][A-Za-z0-9_]*$/.test(id)) {
      throw new Error(
        'Use letters, digits or underscores, starting with a letter or underscore.'
      )
    }
    if (
      binding === 'path' &&
      (id.split('/').some((part) => !part || part === '.' || part === '..') ||
        ['{', '}', '\\', '\0', '\r', '\n'].some((ch) => id.includes(ch)))
    ) {
      throw new Error(
        'Enter a relative file path, such as output/terminals.csv.'
      )
    }
    if (
      binding !== 'name' &&
      ports.some((port) => instanceFileName(port) === id)
    )
      throw new Error('A port with this name already exists.')
    // Never reuse an ID removed in the same gear session: its wires still exist until Save.
    const port_id = crypto.randomUUID()
    document.filePorts[field] = [
      ...explicitFilePorts(ports, side),
      binding === 'path' ? { path: id, port_id } : { id, port_id },
    ]
    document.editedFilePorts = true
    document.edited = true
  },
  moveFilePort(field: FilePortField, index: number, offset: -1 | 1): void {
    if (document?.kind !== 'configuration' || !document.filePorts) return
    const side = field === 'file_inputs' ? 'inputs' : 'outputs'
    const actions = document.dynamicPorts?.[side]?.actions
    if (actions && !actions.includes('reorder')) return
    const ports = document.filePorts[field]
    const next = index + offset
    if (
      !ports ||
      index < 0 ||
      index >= ports.length ||
      next < 0 ||
      next >= ports.length
    )
      return
    const required =
      field === 'file_inputs' ? document.requiredInputs : undefined
    if (
      required?.includes(instanceFileName(ports[index])) &&
      required.includes(instanceFileName(ports[next]))
    )
      return
    const pinned = explicitFilePorts(
      ports,
      field === 'file_inputs' ? 'inputs' : 'outputs'
    )
    pinned.splice(next, 0, ...pinned.splice(index, 1))
    document.filePorts[field] = pinned
    document.editedFilePorts = true
    document.edited = true
  },
  removeFilePort(field: FilePortField, index: number): void {
    if (document?.kind !== 'configuration' || !document.filePorts) return
    const side = field === 'file_inputs' ? 'inputs' : 'outputs'
    const actions = document.dynamicPorts?.[side]?.actions
    if (actions && !actions.includes('remove')) return
    const ports = document.filePorts[field]
    if (
      !ports ||
      (field === 'file_inputs' &&
        document.requiredInputs?.includes(instanceFileName(ports[index])))
    )
      return
    document.filePorts[field] = explicitFilePorts(
      ports,
      field === 'file_inputs' ? 'inputs' : 'outputs'
    ).filter((_, i) => i !== index)
    document.editedFilePorts = true
    document.edited = true
  },
  setRunCondition(condition: RunCondition | null): void {
    if (document?.kind !== 'configuration' || document.runWhen === undefined)
      return
    document.runWhen = condition
    document.edited = true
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
      } else if (document.selection) {
        const node = getNodes().find((item) => item.id === document?.nodeId)
        const selection = $state.snapshot(document.selection)
        validateSelection(selection)
        if (node) saveSelectionValue(node, selection)
      } else {
        const current = getNodes().find((node) => node.id === document?.nodeId)
        const ports = document.editedFilePorts
          ? $state.snapshot(document.filePorts)
          : undefined
        const definition =
          ports && typeof current?.data.type === 'string'
            ? withInstanceFilePorts(getNodeData(current.data.type), ports)
            : undefined
        const condition = $state.snapshot(document.runWhen)
        if (condition)
          validateRunCondition(
            condition,
            conditionFields(document.parameters, document.exposures)
          )
        const configuration = $state.snapshot(document.parameters)
        if (document.generator && isParameterTree(configuration.parameters)) {
          const generator = document.generator
          configuration.parameters = explicitParameters(
            configuration.parameters,
            generator.defaults,
            generator.overrides
          )
          // An exposed leaf needs a value even if it matches its template.
          for (const { path } of document.exposures) {
            if (path[0] !== 'parameters') continue
            let target = configuration.parameters
            let source = document.parameters.parameters as ParameterTree
            for (const [index, key] of path.slice(1).entries()) {
              if (index === path.length - 2)
                target[key] = $state.snapshot(source[key])
              else {
                target[key] ??= {}
                target = target[key] as ParameterTree
                source = source[key] as ParameterTree
              }
            }
          }
        }
        saveNodeConfiguration(
          document.nodeId,
          configuration,
          definition && {
            ...ports,
            arguments: definition.arguments,
            inputs: definition.inputs,
            outputs: definition.outputs,
          },
          document.pendingExposures
            ? $state.snapshot(document.exposures)
            : undefined,
          condition
        )
        document.pendingExposures = false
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
