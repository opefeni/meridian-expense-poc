export type GlRecommendation = {
  expense_id: number | null
  original_expense_id: number
  recommended_code: string
  recommended_name: string
  category: string
  cost_center: string
  match_score: string
  status: 'PROPOSED' | 'CONFIRMED' | 'OVERRIDDEN' | 'REJECTED'
  reason_codes: Array<'CATEGORY_ACCOUNT_MATCH' | 'COST_CENTER_OVERRIDE' | 'FINANCE_OVERRIDE' | 'FINANCE_REJECTED'>
  reasons: string[]
  provenance: Record<string, unknown>
  mapping_snapshot: Record<string, unknown>
  snapshot_hash: string
  reviewed_by: string | null
  review_reason: string | null
  created_at: string
  reviewed_at: string | null
}
