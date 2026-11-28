import {
  WorkflowRequestError,
  type ExecutionDiagnostic,
  type NodeRunStatus,
  type RunStatus,
  type ValidationResult,
} from '../types/executionService'

type Activity = {
  graph: number
  runId?: string
  validated?: ValidationResult['nodes']
  diagnostic?: ExecutionDiagnostic
}

let activity = $state<Activity>()
let lastAttempt = 0

export const canvasRunState = {
  async track(
    graph: number,
    operation: 'submit' | 'validate',
    request: () => Promise<RunStatus | ValidationResult>
  ): Promise<void> {
    const attempt = ++lastAttempt
    const previousRun =
      operation === 'validate' && activity?.graph === graph
        ? activity.runId
        : undefined
    if (operation === 'submit') activity = undefined
    try {
      const result = await request()
      if (attempt !== lastAttempt) return
      const runId = 'run_id' in result ? result.run_id : previousRun
      const validated = 'valid' in result ? result.nodes : undefined
      activity = runId || validated ? { graph, runId, validated } : undefined
    } catch (error) {
      if (attempt === lastAttempt) {
        const diagnostic =
          error instanceof WorkflowRequestError ? error.diagnostic : undefined
        activity =
          previousRun || diagnostic?.qualified_id
            ? { graph, runId: previousRun, diagnostic }
            : undefined
      }
      throw error
    }
  },

  adoptReplay(graph: number, source: string, runId: string) {
    if (activity?.graph === graph && activity.runId === source)
      activity = { graph, runId }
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

  clear() {
    lastAttempt++
    activity = undefined
  },
}
