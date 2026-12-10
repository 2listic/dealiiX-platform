/** File roles and display order are independent of endpoint identities. */
export function instanceFileName(entry) {
  return typeof entry === 'string' ? entry : (entry.id ?? entry.path)
}

export function instancePortId(entry, direction, index) {
  return entry.port_id ?? `${direction.slice(0, -1)}-file-${index + 1}`
}

export function explicitFilePorts(entries, direction) {
  return entries.map((entry, index) => ({
    ...(typeof entry === 'string' ? { path: entry } : entry),
    port_id: instancePortId(entry, direction, index),
  }))
}
