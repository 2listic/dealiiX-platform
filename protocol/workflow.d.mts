import type {
  SavedWorkflow,
  WorkflowDocument,
} from '../src/lib/types/executionService'

type EditorRegistry = Record<string, unknown> & { __backend: { id: string } }

export const editorScopes: unique symbol
export const editorSource: unique symbol
export function editorDefinitions(document: SavedWorkflow, registry: EditorRegistry): EditorRegistry

export function saveWorkflow(
  network: WorkflowDocument,
  registry: EditorRegistry
): SavedWorkflow
export function openWorkflow(
  document: SavedWorkflow,
  registry: EditorRegistry,
  editor?: boolean
): {
  network: WorkflowDocument
  paths: Record<string, string[]>
}
