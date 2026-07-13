export type PolicyDecision = 'WITHIN_POLICY' | 'REQUIRES_APPROVAL' | 'MANUAL_REVIEW'

export type PolicyReasonCode =
  | 'WITHIN_CATEGORY_LIMIT'
  | 'CATEGORY_LIMIT_EXCEEDED'
  | 'CURRENCY_MISMATCH'
  | 'NO_APPLICABLE_POLICY'
  | 'NO_APPROVAL_ROUTE'

export interface PolicyEvaluation {
  expense_id: number | null
  original_expense_id: number
  policy_code: string | null
  policy_version: number | null
  decision: PolicyDecision
  category: string
  expense_amount: string
  currency: string
  limit_amount: string | null
  variance_amount: string | null
  approval_required: boolean
  processing_hold: boolean
  downstream_allowed: boolean
  reason_codes: PolicyReasonCode[]
  reasons: string[]
  rule_snapshot: Record<string, unknown>
  snapshot_hash: string
  evaluated_at: string
}
