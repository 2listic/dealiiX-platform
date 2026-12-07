import { connectedFiles } from '../graph/connectedFiles'
import type { ParameterFileGenerator } from '../types/nodeTypes'
import type { ParameterTree } from '../types/parameterTypes'
import { isParameterLeaf, isParameterTree } from './parameterFileFormat'

export function generatorFiles(id: string, generator: ParameterFileGenerator) {
  function peer(input: boolean, port: string) {
    const node = connectedFiles(id, input, port).next().value
    if (!node) return
    const tree = node.configuration
    const field = (key: string) => {
      const leaf = tree?.[key]
      return isParameterLeaf(leaf) ? leaf.value : undefined
    }
    const path = field('path')
    const produced = field('output_file') === 'true'
    const location = field('location')
    const root =
      !location || location === 'auto'
        ? input
          ? 'workdir'
          : 'rundir'
        : location
    const collection = field('workdir_collection')
    const relative = path?.replace(/^\{workdir\}\//, '')
    const resource = collection && relative
      ? `{workdir}/${collection}/<run>/<stage>/${relative}`
      : path?.startsWith('{') ? path : path && `{${root}}/${path}`
    return {
      resource,
      produced,
      target: field('target'),
      label: resource ?? String(node.name ?? 'Connected File'),
    }
  }
  const template = peer(true, generator.template_port)
  const output = peer(false, generator.output_port)
  return {
    template,
    destination: output?.label ?? `{rundir}/${generator.default_filename}`,
  }
}

export function inheritedParameters(
  defaults: ParameterTree,
  overrides: ParameterTree
): ParameterTree {
  const result = { ...defaults, ...overrides }
  for (const [key, value] of Object.entries(overrides)) {
    const base = defaults[key]
    if (isParameterTree(value) && isParameterTree(base))
      result[key] = inheritedParameters(base, value)
  }
  return result
}

/** Preserve existing explicit settings, including overrides equal to the current template. */
export function explicitParameters(
  tree: ParameterTree,
  defaults: ParameterTree,
  original: ParameterTree
): ParameterTree {
  const result: ParameterTree = {}
  for (const [key, value] of Object.entries(tree)) {
    const base = defaults[key]
    if (isParameterLeaf(value)) {
      if (
        key in original ||
        !isParameterLeaf(base) ||
        value.value !== base.value
      )
        result[key] = value
    } else if (isParameterTree(value)) {
      const before = original[key]
      const nested = explicitParameters(
        value,
        isParameterTree(base) ? base : {},
        isParameterTree(before) ? before : {}
      )
      if (Object.keys(nested).length) result[key] = nested
    }
  }
  return result
}
