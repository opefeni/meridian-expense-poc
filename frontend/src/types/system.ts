export interface HealthResponse { status: string; service: string }
export interface ReadinessResponse { status: string; database: string }
export interface WorkflowState { state: string; allowed_next_states: string[] }
export interface SystemInfoResponse {
  name: string
  version: string
  phase: string
  workflow: WorkflowState[]
  reference_counts: Record<string, number>
}
