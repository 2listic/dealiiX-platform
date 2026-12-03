import type { BackendIdentity, Network } from './nodeTypes'
import type { ParameterTree } from './parameterTypes'
import type { ConfigurationSectionRename } from '../parameters/parameterSectionRename'

export const executionVersion = 1 as const

export type WorkflowDocument = Pick<Network, 'backend' | 'workflow'> &
  Partial<Pick<Network, 'author' | 'date_time_utc'>> & { version?: 1 }

export type WorkflowLocation = { id: string; label: string; writable: boolean }
export type WorkflowEntry = { name: string; revision: string }
export type WorkflowSource = WorkflowEntry & {
  location_id: string
  configuration_digest: string
}
type ArchiveRequest = Pick<
  WorkflowSource,
  'location_id' | 'configuration_digest'
>

export type RegistryDocument = Record<string, unknown> & {
  __backend: BackendIdentity & {
    configuration?: ParameterTree
    features?: string[]
    configuration_section_renames?: ConfigurationSectionRename[]
    configuration_digest?: string
    registry_digest: string
    workflow_locations?: WorkflowLocation[]
  }
}

export type ParameterSource = {
  target_type: string
  resource_id: string
  configuration_digest: string
}
export type ParameterRevision = { revision: string }

export type RegistryProgress = {
  version: typeof executionVersion
  backend: BackendIdentity
  completed: number
  total: number
  nodes: Record<string, unknown>
}

export type ExecutionDiagnostic = {
  code: string
  message: string
  qualified_id?: string
}

export class WorkflowRequestError extends Error {
  constructor(public readonly diagnostic: ExecutionDiagnostic) {
    super(`${diagnostic.code}: ${diagnostic.message}`)
  }
}

export type Phase = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled'
export type NodeRunStatus = {
  qualified_id: string
  state: Phase
  waiting_for?: string
  reused?: boolean
  error?: ExecutionDiagnostic
}

export type ValidationResult = {
  valid: true
  nodes?: Record<string, NodeRunStatus>
}

export type RunStatus = {
  run_id: string
  state: Phase
  source_run_id?: string
  cancellation_requested?: boolean
  scheduling?: {
    revision: number
    state: 'active' | 'draining' | 'paused' | 'resuming'
  }
  error?: ExecutionDiagnostic
  nodes: Record<string, NodeRunStatus>
}

export type ExecutionRequest = { version: typeof executionVersion } & (
  | { operation: 'describe' }
  | (ParameterSource & { operation: 'read_parameters' })
  | (ParameterSource & {
      operation: 'write_parameters'
      parameters: ParameterTree
      expected_revision: string
    })
  | { operation: 'migrate'; document: Record<string, unknown> }
  | (ArchiveRequest & { operation: 'list_workflows' })
  | (ArchiveRequest & { operation: 'read_workflow'; workflow_name: string })
  | (ArchiveRequest & {
      operation: 'write_workflow'
      workflow_name: string
      expected_revision: string | null
      network: WorkflowDocument
    })
  | {
      operation: 'artifact'
      run_id: string
      qualified_id: string
      name: string
      offset: number
    }
  | {
      operation: 'configure'
      configuration: ParameterTree
      configuration_digest: string
    }
  | {
      operation: 'validate' | 'submit'
      network: WorkflowDocument
      configuration_digest: string
      registry_digest: string
    }
  | { operation: 'status'; run_id: string; network?: WorkflowDocument }
  | {
      operation: 'logs' | 'outputs' | 'cancel' | 'pause' | 'resume' | 'replay'
      run_id: string
    }
)

export type RunArtifact = {
  name: string
  media_type: string
  view_path?: string
}

type ExecutionResults = {
  describe: RegistryDocument
  configure: RegistryDocument
  validate: ValidationResult
  submit: RunStatus
  status: RunStatus
  cancel: RunStatus
  pause: RunStatus
  resume: RunStatus
  replay: RunStatus
  migrate: { network: WorkflowDocument; changes: string[] }
  list_workflows: { entries: WorkflowEntry[] }
  read_workflow: WorkflowEntry & { network: WorkflowDocument }
  write_workflow: WorkflowEntry
  read_parameters: ParameterRevision & { parameters: ParameterTree }
  write_parameters: ParameterRevision
  artifact: {
    name: string
    media_type: string
    data: string
    next_offset: number | null
  }
  logs: { run_id: string; logs: Record<string, string> }
  outputs: { run_id: string; outputs: Record<string, RunArtifact[]> }
}

export type ExecutionReply = { version: typeof executionVersion } & (
  | { error: ExecutionDiagnostic; operation?: keyof ExecutionResults }
  | {
      [K in keyof ExecutionResults]: {
        operation: K
        result: ExecutionResults[K]
      }
    }[keyof ExecutionResults]
)
