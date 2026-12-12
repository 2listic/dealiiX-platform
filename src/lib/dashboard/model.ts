import Ajv2020 from 'ajv/dist/2020'
import schema from '../../../schemas/dashboard-v1.schema.json'
import {
  isSubGraphNodeDefinition,
  ORCHESTRATOR_FILE_NODES,
  type LeanNodes,
  type NetworkEdges,
} from '../types/nodeTypes'
import { parameterAtPath } from '../parameters/parameterPorts'

export const dashboardKey = 'dealiix.dashboard.v1'

export type ArtifactSource = { node_path: string[]; name: string }
export type GridPosition = { x: number; y: number; w: number; h: number }
type SimpleKind = 'inputs' | 'run_status' | 'run_controls' | 'stages'
export type DashboardItem = { id: string; label?: string } & (
  | { kind: SimpleKind }
  | { kind: 'text'; text: string }
  | { kind: 'image' | 'open_artifact'; source: ArtifactSource }
  | {
      kind: 'csv_plot'
      source: ArtifactSource
      x_column: string
      y_columns: string[]
    }
)
export type DashboardPanel = {
  id: string
  label?: string
  grid?: GridPosition
  items: DashboardItem[]
}
export type DashboardView = { name: string; panels: DashboardPanel[] }
export type DashboardDocument = {
  version: 1
  default_view: string
  views: Record<string, DashboardView>
}

const validates = new Ajv2020().compile<DashboardDocument>(schema)
const unique = (entries: { id: string }[]) =>
  new Set(entries.map(({ id }) => id)).size === entries.length

/** Read a versioned dashboard or restore the original player and any saved prototype positions. */
export function readDashboards(value: unknown): DashboardDocument {
  if (
    validates(value) &&
    Object.hasOwn(value.views, value.default_view) &&
    Object.values(value.views).every(
      ({ panels }) =>
        unique(panels) && panels.every(({ items }) => unique(items))
    )
  )
    return structuredClone(value)

  const panels: DashboardPanel[] = [
    {
      id: 'inputs',
      label: 'Run inputs',
      grid: { x: 0, y: 0, w: 7, h: 8 },
      items: [
        { id: 'inputs', kind: 'inputs' },
        { id: 'controls', kind: 'run_controls' },
      ],
    },
    {
      id: 'status',
      label: 'Last dashboard run',
      grid: { x: 7, y: 0, w: 5, h: 4 },
      items: [{ id: 'status', kind: 'run_status' }],
    },
    {
      id: 'stages',
      label: 'Run stages',
      grid: { x: 7, y: 4, w: 5, h: 4 },
      items: [{ id: 'stages', kind: 'stages' }],
    },
  ]
  if (Array.isArray(value)) {
    for (const panel of panels) {
      const match = value.find((entry) => entry?.id === panel.id)
      if (!match) continue
      const { x, y, w, h } = match
      if (validGridPosition({ x, y, w, h })) panel.grid = { x, y, w, h }
    }
  }
  return {
    version: 1,
    default_view: 'dashboard',
    views: { dashboard: { name: 'Dashboard', panels } },
  }
}

/** Return whether the current GridStack viewport can use this stored position. */
export function validGridPosition(
  position: Partial<GridPosition>
): position is GridPosition {
  const { x, y, w, h } = position
  return (
    x !== undefined &&
    y !== undefined &&
    w !== undefined &&
    h !== undefined &&
    [x, y, w, h].every(Number.isInteger) &&
    x >= 0 &&
    y >= 0 &&
    w > 0 &&
    h > 0 &&
    x + w <= 12 &&
    y + h <= 200
  )
}

/** Collect named artifact sources from declared stage outputs and explicit File nodes. */
export function declaredArtifacts(
  graph: { nodes: LeanNodes; edges: NetworkEdges },
  parents: string[] = [],
  labels: string[] = []
): { source: ArtifactSource; label: string }[] {
  return Object.entries(graph.nodes).flatMap(([key, node]) => {
    const node_path = [...parents, node.stable_id ?? key]
    const pathLabels = [...labels, node.name || node.stable_id || key]
    const names = (node.file_outputs ?? []).flatMap((port) =>
      typeof port === 'string' ? [port] : port.path ? [port.path] : []
    )
    const entries = names.map((name) => ({
      source: { node_path, name },
      label: [...pathLabels, name].join(' / '),
    }))
    if (isSubGraphNodeDefinition(node)) {
      entries.push(
        ...declaredArtifacts(node.value.workflow, node_path, pathLabels)
      )
    } else if (
      ORCHESTRATOR_FILE_NODES.has(node.type) ||
      /^mock::(?:Generic|Local|Remote)File$/.test(node.type)
    ) {
      const name =
        node.configuration &&
        parameterAtPath(node.configuration, ['path'])?.value
      if (name) {
        const input = Object.values(graph.edges).find(
          (edge) => String(edge.target) === key
        )
        const producer = input && graph.nodes[input.source]
        const path =
          producer && input
            ? [...parents, producer.stable_id ?? String(input.source)]
            : node_path
        entries.push({
          source: { node_path: path, name },
          label: [...pathLabels, name].join(' / '),
        })
      }
    }
    return entries
  })
}
