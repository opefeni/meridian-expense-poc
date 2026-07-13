export interface OcrResult {
  expense_id: number
  status: string
  vendor: string | null
  expense_date: string | null
  amount: string | null
  currency: string
  tax_amount: string | null
  category: string | null
  confidence: number
  field_confidence: Record<string, number>
  warnings: string[]
  provider: string
  model_name: string
  attempt_count: number
  error_code: string | null
  error_message: string | null
  prompt_injection_detected: boolean
  latency_ms: number | null
  started_at: string | null
  completed_at: string | null
  confirmed_at: string | null
}

export interface OcrConfirmation {
  vendor: string
  expense_date: string
  amount: string
  currency: string
  tax_amount: string | null
  category: string
}
