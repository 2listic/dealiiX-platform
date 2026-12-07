export function canvasRegistry<H>(
  registry: Record<string, unknown> & { __backend: H }
): Record<string, unknown> & { __backend: H }
