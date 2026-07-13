export type NetSuitePosting = {
  id: number
  original_expense_id: number
  idempotency_key: string
  request_fingerprint: string
  status: 'PENDING' | 'POSTED' | 'FAILED' | 'UNCERTAIN' | 'RECONCILING'
  provider: string
  adapter_version: string
  payload_schema_version: string
  request_snapshot: Record<string, unknown>
  request_snapshot_hash: string
  response_snapshot: Record<string, unknown>
  response_snapshot_hash: string | null
  external_reference: string | null
  attempt_count: number
  error_code: string | null
  error_message: string | null
  posted_by_employee_number: string
  created_at: string
  completed_at: string | null
  last_reconciled_at: string | null
}
