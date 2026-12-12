const dashboardPanels = [
  { id: 'inputs', x: 0, y: 0, w: 7, h: 8, minW: 4, minH: 4 },
  { id: 'status', x: 7, y: 0, w: 5, h: 4, minW: 3, minH: 3 },
  { id: 'stages', x: 7, y: 4, w: 5, h: 4, minW: 3, minH: 3 },
]

export const dashboardLayoutKey = 'dealiix.dashboard.v1'
export type DashboardLayout = Pick<
  (typeof dashboardPanels)[number],
  'id' | 'x' | 'y' | 'w' | 'h'
>[]

/** @returns Fresh positions for each built-in dashboard panel. */
export function defaultDashboardLayout(): DashboardLayout {
  return dashboardPanels.map(({ id, x, y, w, h }) => ({ id, x, y, w, h }))
}

/**
 * Read the dashboard positions stored in a workflow extension.
 * @param value - Untrusted layout data.
 * @returns The validated layout or the built-in layout if positions are missing or invalid.
 */
export function readDashboardLayout(value: unknown): DashboardLayout {
  if (!Array.isArray(value) || value.length !== dashboardPanels.length)
    return defaultDashboardLayout()

  const layout: DashboardLayout = []
  for (const { id, minW, minH } of dashboardPanels) {
    const item = value.find((entry) => entry?.id === id)
    if (!item) return defaultDashboardLayout()
    const { x, y, w, h } = item
    if (
      ![x, y, w, h].every(Number.isInteger) ||
      x < 0 ||
      y < 0 ||
      w < minW ||
      h < minH ||
      x + w > 12 ||
      y + h > 200
    )
      return defaultDashboardLayout()
    layout.push({ id, x, y, w, h })
  }
  return layout
}
