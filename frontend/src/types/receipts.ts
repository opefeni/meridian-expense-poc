export interface Receipt {
  expense_id: number
  receipt_id: number
  original_filename: string
  mime_type: string
  size_bytes: number
  sha256: string
  status: string
  created_at: string
  retention_until: string
}

export interface ReceiptList {
  items: Receipt[]
  total: number
  limit: number
  offset: number
}
