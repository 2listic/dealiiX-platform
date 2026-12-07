import {
  WorkflowRequestError,
  type ExecutionDiagnostic,
  type NodeRunStatus,
  type RunStatus,
  type ValidationResult,
} from '../types/executionService'
import { graphHistoryState } from './graphStack.svelte'

type Activity = {
  graph: number
  revision: number
  workflow: string
  runId?: string
  validated?: ValidationResult['nodes']
  diagnostic?: ExecutionDiagnostic
}

let activity = $state<Activity>()
let lastAttempt = 0

export const canvasRunState = {
  async track(
    graph: number,
    workflow: string,
    operation: 'submit' | 'validate' | 'reconnect',
    request: () => Promise<RunStatus | ValidationResult>
  ): Promise<void> {
    const attempt = ++lastAttempt
    const revision = graphHistoryState.revision
    const previous =
      activity?.graph === graph && activity.workflow === workflow
        ? activity
        : undefined
    const previousRun = operation === 'validate' ? previous?.runId : undefined
    if (operation !== 'validate') {
      activity = previous?.validated
        ? { graph, revision: previous.revision, workflow, validated: previous.validated }
        : undefined
    }
    try {
      const result = await request()
      if (attempt !== lastAttempt) return
      const runId = 'run_id' in result ? result.run_id : previousRun
      const validated = 'valid' in result ? result.nodes : undefined
      activity =
        runId || validated ? { graph, revision, workflow, runId, validated } : undefined
    } catch (error) {
      if (attempt === lastAttempt) {
        const diagnostic =
          error instanceof WorkflowRequestError ? error.diagnostic : undefined
        activity =
          previousRun || diagnostic?.qualified_id
            ? { graph, revision, workflow, runId: previousRun, diagnostic }
            : undefined
      }
      throw error
    }
  },

  adoptReplay(
    graph: number,
    workflow: string | undefined,
    source: string,
    runId: string
  ) {
    if (activity?.graph !== graph || activity.runId !== source) return false
    if (activity.workflow !== workflow) {
      if (workflow !== undefined) activity = undefined
      return false
    }
    activity = { graph, revision: graphHistoryState.revision, workflow, runId }
    return true
  },

  runId(graph: number) {
    return activity?.graph === graph ? activity.runId : undefined
  },

  node(
    graph: number,
    qualifiedId: string,
    getRun: (_runId: string) => RunStatus | undefined,
    isRunPending: (_runId: string) => boolean
  ): NodeRunStatus | undefined {
    if (activity?.graph !== graph) return
    const error = activity.diagnostic
    if (error?.qualified_id === qualifiedId)
      return { qualified_id: qualifiedId, state: 'failed', error }
    const run = activity.runId ? getRun(activity.runId) : undefined
    if (run && isRunPending(run.run_id)) {
      return run.nodes[qualifiedId]
    }
    return (activity.validated ?? run?.nodes)?.[qualifiedId]
  },

  values(
    graph: number,
    qualifiedId: string,
    getRun: (_runId: string) => RunStatus | undefined,
    isRunPending: (_runId: string) => boolean
  ): Pick<NodeRunStatus, 'input_value' | 'output_value' | 'port_values'> | undefined {
    if (activity?.revision !== graphHistoryState.revision) return
    return this.node(graph, qualifiedId, getRun, isRunPending)
  },

  clear() {
    lastAttempt++
    activity = undefined
  },
}
