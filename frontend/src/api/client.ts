import type { AdpExport } from '../types/adp'
import type { ApprovalRequest } from '../types/approval'
import type { GlRecommendation } from '../types/gl'
import type { OcrConfirmation, OcrResult } from '../types/ocr'
import type { NetSuitePosting } from '../types/netsuite'
import type { PolicyEvaluation } from '../types/policy'
import type { Receipt, ReceiptList } from '../types/receipts'
import type { HealthResponse, ReadinessResponse, SystemInfoResponse } from '../types/system'

const baseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'
const employeeNumber = import.meta.env.VITE_DEMO_EMPLOYEE_NUMBER ?? 'EMP-1001'
const requestTimeoutMs = 10_000

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
  }
}

function identityHeaders(): Record<string, string> {
  return { 'X-Employee-Number': employeeNumber }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const controller = new AbortController()
  const timeout = window.setTimeout(() => controller.abort(), requestTimeoutMs)
  try {
    const response = await fetch(`${baseUrl}${path}`, {
      ...init,
      signal: controller.signal,
      headers: { ...identityHeaders(), ...init.headers },
    })
    if (!response.ok) {
      const body = (await response.json().catch(() => null)) as { detail?: string } | null
      throw new ApiError(body?.detail ?? `API request failed with status ${response.status}`, response.status)
    }
    return (await response.json()) as T
  } finally {
    window.clearTimeout(timeout)
  }
}

export const api = {
  postNetSuite: (expenseId: number) => request<NetSuitePosting>(`/expenses/${expenseId}/netsuite/post`, {
    method: 'POST',
    headers: {
      'X-Employee-Number': 'ACC-5001',
      'X-User-Role': 'ACCOUNTING_POSTER',
      'Idempotency-Key': `expense-${expenseId}-netsuite-v1`,
    },
  }),
  getNetSuitePosting: (expenseId: number) => request<NetSuitePosting>(
    `/expenses/${expenseId}/netsuite/posting`,
    { headers: { 'X-Employee-Number': 'ACC-5001', 'X-User-Role': 'ACCOUNTING_POSTER' } },
  ),
  retryNetSuite: (expenseId: number) => request<NetSuitePosting>(`/expenses/${expenseId}/netsuite/retry`, {
    method: 'POST',
    headers: { 'X-Employee-Number': 'ACC-5001', 'X-User-Role': 'ACCOUNTING_POSTER' },
  }),
  reconcileNetSuite: (expenseId: number) => request<NetSuitePosting>(`/expenses/${expenseId}/netsuite/reconcile`, {
    method: 'POST',
    headers: { 'X-Employee-Number': 'ACC-5001', 'X-User-Role': 'ACCOUNTING_POSTER' },
  }),
  generateAdp: (expenseId: number) => request<AdpExport>('/adp/exports', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Employee-Number': 'PAY-4001', 'X-User-Role': 'PAYROLL_OPERATOR' },
    body: JSON.stringify({ expense_ids: [expenseId], batch_key: `expense-${expenseId}-adp-v1` }),
  }),
  routeApproval: (expenseId: number) => request<ApprovalRequest>(`/expenses/${expenseId}/approval`, { method: 'POST' }),
  getApproval: (expenseId: number) => request<ApprovalRequest>(`/expenses/${expenseId}/approval`),
  decideApproval: (expenseId: number, action: 'APPROVE' | 'REJECT', reason?: string) =>
    request<ApprovalRequest>(`/expenses/${expenseId}/approval/decision`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        'X-Employee-Number': 'MGR-3001',
        'X-User-Role': 'APPROVER',
      },
      body: JSON.stringify({ action, reason }),
    }),
  health: () => request<HealthResponse>('/health/live'),
  readiness: () => request<ReadinessResponse>('/health/ready'),
  systemInfo: () => request<SystemInfoResponse>('/system/info'),
  receipts: (limit = 25, offset = 0) => request<ReceiptList>(`/receipts?limit=${limit}&offset=${offset}`),
  runOcr: (expenseId: number) => request<OcrResult>(`/expenses/${expenseId}/ocr`, { method: 'POST' }),
  getOcr: (expenseId: number) => request<OcrResult>(`/expenses/${expenseId}/ocr`),
  evaluatePolicy: (expenseId: number) =>
    request<PolicyEvaluation>(`/expenses/${expenseId}/policy`, { method: 'POST' }),
  getPolicy: (expenseId: number) => request<PolicyEvaluation>(`/expenses/${expenseId}/policy`),
  recommendGl: (expenseId: number) => request<GlRecommendation>(`/expenses/${expenseId}/gl`, { method: 'POST' }),
  getGl: (expenseId: number) => request<GlRecommendation>(`/expenses/${expenseId}/gl`),
  reviewGl: (expenseId: number, action: 'CONFIRM' | 'OVERRIDE' | 'REJECT', accountCode?: string, reason?: string) =>
    request<GlRecommendation>(`/expenses/${expenseId}/gl/review`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        'X-Employee-Number': 'FIN-2001',
        'X-User-Role': 'FINANCE_REVIEWER',
      },
      body: JSON.stringify({ action, account_code: accountCode, reason }),
    }),
  confirmOcr: (expenseId: number, payload: OcrConfirmation) =>
    request<OcrResult>(`/expenses/${expenseId}/ocr/confirm`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  uploadReceipt: (file: File): Promise<Receipt> => {
    const form = new FormData()
    form.append('file', file)
    return request<Receipt>('/receipts', {
      method: 'POST',
      headers: { 'Idempotency-Key': crypto.randomUUID() },
      body: form,
    })
  },
}
