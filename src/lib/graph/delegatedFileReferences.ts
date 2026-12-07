import { graphStackState } from '../stores/graphStack.svelte'
import { isParameterLeaf } from '../parameters/parameterFileFormat'
import type {
  FileReferenceTemplates,
  SubGraphNodeDefinition,
} from '../types/nodeTypes'
import { portId } from './networkNode'
import { connectedFiles } from './connectedFiles'
import { instanceFilePort } from './groupExposure'

export function delegatedFileReferences() {
  for (let depth = 0; ; depth++) {
    const child = graphStackState.getParentContext(depth)
    if (!child) return
    if (!child.usesRegistryPorts) continue
    const parent = graphStackState.getParentContext(depth + 1)
    const owner = parent?.current.nodes.find((n) => n.id === child.parentNodeId)
    const stage = owner?.data as SubGraphNodeDefinition | undefined
    const templates = stage?.file_references
    if (!stage || !owner || !templates) return

    const choices = new Map<string, string>()
    const valid = new Set<string>()
    for (const side of ['inputs', 'outputs'] as const) {
      const input = side === 'inputs'
      const direction = input ? 'input' : 'output'
      const entries = input ? stage.file_inputs : stage.file_outputs
      for (const [index, arg] of stage[side].entries()) {
        if (stage.arguments[arg]?.type !== templates.file_type) continue
        const port = portId(stage, side, direction + '-' + index)
        if (!port) continue
        const entry = instanceFilePort(stage, side, port)
        const insert = (id: string) => templates[side].replace('{id}', () => id)
        const declared =
          typeof entry === 'string'
            ? entry
            : !entries?.length && templates.declared_outputs?.[port]
        if (!input && declared) valid.add(insert(declared))
        for (const file of connectedFiles(owner.id, input, port, depth + 1)) {
          const field = file.configuration?.path
          if (!isParameterLeaf(field)) continue
          const path = field.value.replace(
            /^\{(?:workdir|rundir|workflowdir)\}\//,
            ''
          )
          const alias = typeof entry === 'object' ? entry.id : path
          if (input && templates.input_directory) {
            for (const id of [path, alias]) {
              if (id)
                valid.add(templates.input_directory.replace('{id}', () => id))
            }
          }
          if (path) valid.add(insert(path))
          if (!alias) continue
          const token = insert(alias)
          valid.add(token)
          choices.set(
            token,
            (input ? 'Input' : 'Output') +
              ' · ' +
              alias +
              (path && path !== alias ? ' — ' + path : '')
          )
        }
      }
    }
    return { templates, choices, valid }
  }
}

export function unresolvedFileReferences(
  value: string,
  templates: FileReferenceTemplates,
  valid: Set<string>
) {
  const unknown = new Set<string>()
  for (const template of [
    templates.inputs,
    templates.outputs,
    templates.input_directory,
  ]) {
    if (!template) continue
    const [prefix, suffix] = template.split('{id}')
    if (!prefix || !suffix) continue
    let at = 0
    while ((at = value.indexOf(prefix, at)) !== -1) {
      const end = value.indexOf(suffix, at + prefix.length)
      if (end < 0) {
        unknown.add(value.slice(at))
        break
      }
      const token = value.slice(at, end + suffix.length)
      if (!valid.has(token)) unknown.add(token)
      at = end + suffix.length
    }
  }
  return [...unknown]
}
