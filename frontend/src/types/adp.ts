export type AdpExport = {
  id: number
  batch_key: string
  request_fingerprint: string
  status: 'GENERATED' | 'DOWNLOADED'
  generated_by_employee_number: string
  file_name: string
  row_count: number
  total_amount: string
  currency: string
  sha256: string
  schema_version: string
  download_count: number
  last_downloaded_at: string | null
  created_at: string
}
