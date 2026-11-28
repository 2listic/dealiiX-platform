import { normalizeWorkspacePath } from '../utils/workspacePath'

/**
 * Builds a visualizer deep link without loading the reactive settings store.
 * @param visualizerUrl - Base URL of the visualizer service.
 * @param fileName - Dataset name under the visualizer's shared data directory.
 * @returns URL that opens the requested VTK file.
 * @throws Error when the visualizer URL or filename is invalid.
 */
export const buildVtkVisualizerUrl = (
  visualizerUrl: string,
  fileName: string
): string => {
  if (!visualizerUrl.trim()) {
    throw new Error('A VTK visualizer URL is required')
  }
  const path = fileName.trim().replace(/^\{(?:workdir|workflowdir)\}\//, '')
  if (/[{}]/.test(path)) {
    throw new Error(
      'The visualizer needs a dataset path relative to its shared data directory'
    )
  }
  const relativeFileName = normalizeWorkspacePath(path)
  const baseUrl = visualizerUrl.endsWith('/')
    ? visualizerUrl
    : `${visualizerUrl}/`
  const url = new URL('api/open', baseUrl)
  url.searchParams.set('file', relativeFileName)
  return url.toString()
}
