export type ApprovalRequest = {
  expense_id: number | null
  original_expense_id: number
  approver_employee_number: string | null
  approver_email: string | null
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'AUTO_APPROVED'
  amount: string
  currency: string
  route_code: string
  route_snapshot: Record<string, unknown>
  reason_codes: string[]
  reasons: string[]
  decision_reason: string | null
  requested_at: string
  decided_at: string | null
}
