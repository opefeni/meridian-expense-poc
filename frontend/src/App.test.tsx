import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import App from './App'

const health = { status: 'ok', service: 'Meridian Expense POC' }
const readiness = { status: 'ready', database: 'connected' }
const system = {
  name: 'Meridian',
  version: '0.8.0',
  phase: 'Phase 5 — explainable GL recommendation and confirmation',
  workflow: [{ state: 'UPLOADED', allowed_next_states: ['OCR_COMPLETED'] }],
  reference_counts: {},
}
const emptyList = { items: [], total: 0, limit: 25, offset: 0 }

function jsonResponse(body: unknown, ok = true, status = 200) {
  return Promise.resolve({ ok, status, json: async () => body })
}

function mockInitialRequests() {
  const responses = [health, readiness, system, emptyList]
  let index = 0
  return vi.fn(() => jsonResponse(responses[index++]))
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('renders phase 5 GL recommendation experience', async () => {
  vi.stubGlobal('fetch', mockInitialRequests())
  render(<App />)
  expect(screen.getByRole('heading', { name: 'Upload a receipt' })).toBeInTheDocument()
  await waitFor(() => expect(screen.getByText('Backend and database ready')).toBeInTheDocument())
  expect(screen.getByLabelText('Receipt file')).toBeInTheDocument()
})

test('uploads a receipt and refreshes the list', async () => {
  const receipt = {
    expense_id: 1,
    receipt_id: 1,
    original_filename: 'meal.png',
    mime_type: 'image/png',
    size_bytes: 100,
    sha256: 'a'.repeat(64),
    status: 'UPLOADED',
    created_at: '2026-07-12T00:00:00Z',
    retention_until: '2026-08-11T00:00:00Z',
  }
  let receiptReads = 0
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/health/live')) return jsonResponse(health)
      if (url.endsWith('/health/ready')) return jsonResponse(readiness)
      if (url.endsWith('/system/info')) return jsonResponse(system)
      if (url.includes('/receipts') && init?.method === 'POST') return jsonResponse(receipt, true, 201)
      if (url.includes('/receipts')) {
        receiptReads += 1
        return jsonResponse(receiptReads === 1 ? emptyList : { ...emptyList, items: [receipt], total: 1 })
      }
      return jsonResponse({}, false, 404)
    }),
  )
  vi.stubGlobal('crypto', { randomUUID: () => 'request-1' })

  render(<App />)
  await waitFor(() => expect(screen.getByText('No receipts uploaded yet.')).toBeInTheDocument())
  const fileInput = screen.getByLabelText('Receipt file')
  fireEvent.change(fileInput, {
    target: { files: [new File(['x'], 'meal.png', { type: 'image/png' })] },
  })
  fireEvent.submit(fileInput.closest('form') as HTMLFormElement)

  await waitFor(() => expect(screen.getByText('meal.png')).toBeInTheDocument())
})

test('surfaces receipt refresh failures', async () => {
  const fetchMock = vi
    .fn()
    .mockImplementationOnce(() => jsonResponse(health))
    .mockImplementationOnce(() => jsonResponse(readiness))
    .mockImplementationOnce(() => jsonResponse(system))
    .mockImplementationOnce(() => jsonResponse({ detail: 'Unable to load receipts' }, false, 503))
  vi.stubGlobal('fetch', fetchMock)

  render(<App />)
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Unable to load receipts'))
})


test('runs OCR, polls, and displays extracted fields', async () => {
  const receipt = {
    expense_id: 7, receipt_id: 7, original_filename: 'cafe.png', mime_type: 'image/png',
    size_bytes: 100, sha256: 'b'.repeat(64), status: 'UPLOADED',
    created_at: '2026-07-12T00:00:00Z', retention_until: '2026-08-11T00:00:00Z',
  }
  const completed = {
    expense_id: 7, status: 'COMPLETED', vendor: 'MERIDIAN CAFE', expense_date: '2026-07-12',
    amount: '42.50', currency: 'CAD', tax_amount: '2.50', category: 'Meals', confidence: 0.9,
    field_confidence: {}, warnings: [], provider: 'tesseract', model_name: 'tesseract-5',
    attempt_count: 1, error_code: null, error_message: null, prompt_injection_detected: false,
    latency_ms: 120, started_at: null, completed_at: null, confirmed_at: null,
  }
  let ocrReads = 0
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url.endsWith('/health/live')) return jsonResponse(health)
    if (url.endsWith('/health/ready')) return jsonResponse(readiness)
    if (url.endsWith('/system/info')) return jsonResponse(system)
    if (url.includes('/receipts')) return jsonResponse({ ...emptyList, items: [receipt], total: 1 })
    if (url.endsWith('/expenses/7/ocr') && init?.method === 'POST') return jsonResponse(completed, true, 202)
    if (url.endsWith('/expenses/7/ocr')) {
      ocrReads += 1
      return jsonResponse(ocrReads === 1 ? { ...completed, status: 'PROCESSING' } : completed)
    }
    return jsonResponse({}, false, 404)
  }))
  render(<App />)
  await waitFor(() => expect(screen.getByText('cafe.png')).toBeInTheDocument())
  fireEvent.click(screen.getByRole('button', { name: 'Run OCR' }))
  await waitFor(() => expect(screen.getByDisplayValue('MERIDIAN CAFE')).toBeInTheDocument())
  expect(screen.getByText(/Provider: tesseract/)).toBeInTheDocument()
})


test('evaluates policy from employee-confirmed data and displays the decision', async () => {
  const receipt = {
    expense_id: 9,
    receipt_id: 9,
    original_filename: 'meal.png',
    mime_type: 'image/png',
    size_bytes: 100,
    sha256: 'c'.repeat(64),
    status: 'EMPLOYEE_CONFIRMED',
    created_at: '2026-07-12T00:00:00Z',
    retention_until: '2026-08-11T00:00:00Z',
  }
  const confirmed = {
    expense_id: 9,
    status: 'CONFIRMED',
    vendor: 'MERIDIAN CAFE',
    expense_date: '2026-07-12',
    amount: '90.00',
    currency: 'CAD',
    tax_amount: '4.50',
    category: 'Meals',
    confidence: 0.9,
    field_confidence: {},
    warnings: [],
    provider: 'tesseract',
    model_name: 'tesseract-5',
    attempt_count: 1,
    error_code: null,
    error_message: null,
    prompt_injection_detected: false,
    latency_ms: 120,
    started_at: null,
    completed_at: null,
    confirmed_at: '2026-07-12T00:01:00Z',
  }
  const evaluation = {
    expense_id: 9,
    decision: 'REQUIRES_APPROVAL',
    category: 'Meals',
    expense_amount: '90.00',
    currency: 'CAD',
    limit_amount: '75.00',
    variance_amount: '15.00',
    approval_required: true,
    processing_hold: false,
    downstream_allowed: true,
    reason_codes: ['CATEGORY_LIMIT_EXCEEDED'],
    policy_code: 'EXP-MEALS',
    policy_version: 1,
    original_expense_id: 9,
    snapshot_hash: 'd'.repeat(64),
    reasons: ['Meals amount exceeds the policy limit by 15.00 CAD'],
    rule_snapshot: { matched: true },
    evaluated_at: '2026-07-12T00:02:00Z',
  }
  let receiptReads = 0
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/health/live')) return jsonResponse(health)
      if (url.endsWith('/health/ready')) return jsonResponse(readiness)
      if (url.endsWith('/system/info')) return jsonResponse(system)
      if (url.includes('/receipts')) {
        receiptReads += 1
        return jsonResponse({ ...emptyList, items: [receipt], total: 1 })
      }
      if (url.endsWith('/expenses/9/ocr')) return jsonResponse(confirmed)
      if (url.endsWith('/expenses/9/policy') && init?.method === 'POST') return jsonResponse(evaluation)
      return jsonResponse({}, false, 404)
    }),
  )

  render(<App />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Evaluate policy' })).toBeInTheDocument())
  fireEvent.click(screen.getByRole('button', { name: 'Evaluate policy' }))
  await waitFor(() => expect(screen.getByText('REQUIRES APPROVAL')).toBeInTheDocument())
  expect(screen.getByText(/exceeds the policy limit/)).toBeInTheDocument()
  expect(receiptReads).toBeGreaterThan(1)
})


test.each([
  {
    decision: 'WITHIN_POLICY',
    approvalRequired: false,
    processingHold: false,
    downstreamAllowed: true,
    reasonCode: 'WITHIN_CATEGORY_LIMIT',
    expectedText: 'No policy approval required',
  },
  {
    decision: 'MANUAL_REVIEW',
    approvalRequired: false,
    processingHold: true,
    downstreamAllowed: false,
    reasonCode: 'NO_APPLICABLE_POLICY',
    expectedText: 'Manual review hold — downstream processing blocked',
  },
])('renders $decision policy disposition', async ({
  decision, approvalRequired, processingHold, downstreamAllowed, reasonCode, expectedText,
}) => {
  const receipt = {
    expense_id: 12, receipt_id: 12, original_filename: 'policy.png', mime_type: 'image/png',
    size_bytes: 100, sha256: 'e'.repeat(64),
    status: decision === 'MANUAL_REVIEW' ? 'POLICY_REVIEW_REQUIRED' : 'POLICY_CHECKED',
    created_at: '2026-07-12T00:00:00Z', retention_until: '2026-08-11T00:00:00Z',
  }
  const policy = {
    expense_id: 12, original_expense_id: 12, policy_code: 'EXP-MEALS', policy_version: 1,
    decision, category: 'Meals', expense_amount: '40.00', currency: 'CAD', limit_amount: '75.00',
    variance_amount: '0.00', approval_required: approvalRequired, processing_hold: processingHold,
    downstream_allowed: downstreamAllowed, reason_codes: [reasonCode], reasons: ['Policy result'],
    rule_snapshot: { matched: true }, snapshot_hash: 'f'.repeat(64), evaluated_at: '2026-07-12T00:02:00Z',
  }
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
    const url = String(input)
    if (url.endsWith('/health/live')) return jsonResponse(health)
    if (url.endsWith('/health/ready')) return jsonResponse(readiness)
    if (url.endsWith('/system/info')) return jsonResponse(system)
    if (url.includes('/receipts')) return jsonResponse({ ...emptyList, items: [receipt], total: 1 })
    if (url.endsWith('/expenses/12/ocr')) return jsonResponse({ status: 'CONFIRMED' })
    if (url.endsWith('/expenses/12/policy')) return jsonResponse(policy)
    return jsonResponse({}, false, 404)
  }))
  render(<App />)
  await waitFor(() => expect(screen.getByText(String(decision).replaceAll('_', ' '))).toBeInTheDocument())
  expect(screen.getByText(expectedText)).toBeInTheDocument()
  expect(screen.getByText(`Reason code: ${reasonCode}`)).toBeInTheDocument()
})

test('recommends and confirms a GL account for a policy-cleared expense', async () => {
  const receipt = {
    expense_id: 21, receipt_id: 21, original_filename: 'meal.png', mime_type: 'image/png',
    size_bytes: 100, sha256: 'g'.repeat(64), status: 'POLICY_CHECKED',
    created_at: '2026-07-12T00:00:00Z', retention_until: '2026-08-11T00:00:00Z',
  }
  const policy = {
    expense_id: 21, original_expense_id: 21, policy_code: 'EXP-MEALS', policy_version: 1,
    decision: 'WITHIN_POLICY', category: 'Meals', expense_amount: '40.00', currency: 'CAD',
    limit_amount: '75.00', variance_amount: '0.00', approval_required: false,
    processing_hold: false, downstream_allowed: true, reason_codes: ['WITHIN_CATEGORY_LIMIT'],
    reasons: ['Within policy'], rule_snapshot: { matched: true }, snapshot_hash: 'h'.repeat(64),
    evaluated_at: '2026-07-12T00:02:00Z',
  }
  const recommendation = {
    expense_id: 21, original_expense_id: 21, recommended_code: '6226',
    recommended_name: 'Meals - Operations', category: 'Meals', cost_center: 'CC-4100',
    match_score: '1.000', status: 'PROPOSED', reason_codes: ['COST_CENTER_OVERRIDE'],
    reasons: ['Matched Meals to GL 6226'], provenance: { engine: 'deterministic-gl-mapping' },
    mapping_snapshot: { mapping_version: 1 }, snapshot_hash: 's'.repeat(64),
    reviewed_by: null, review_reason: null, created_at: '2026-07-12T00:03:00Z', reviewed_at: null,
  }
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url.endsWith('/health/live')) return jsonResponse(health)
    if (url.endsWith('/health/ready')) return jsonResponse(readiness)
    if (url.endsWith('/system/info')) return jsonResponse(system)
    if (url.includes('/receipts')) return jsonResponse({ ...emptyList, items: [receipt], total: 1 })
    if (url.endsWith('/expenses/21/ocr')) return jsonResponse({ status: 'CONFIRMED' })
    if (url.endsWith('/expenses/21/policy')) return jsonResponse(policy)
    if (url.endsWith('/expenses/21/gl') && init?.method === 'POST') return jsonResponse(recommendation)
    if (url.endsWith('/expenses/21/gl/review') && init?.method === 'PATCH') {
      return jsonResponse({ ...recommendation, status: 'CONFIRMED', reviewed_by: 'FIN-2001' })
    }
    if (url.endsWith('/expenses/21/gl')) return jsonResponse({}, false, 404)
    return jsonResponse({}, false, 404)
  }))
  render(<App />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Recommend GL account' })).toBeInTheDocument())
  fireEvent.click(screen.getByRole('button', { name: 'Recommend GL account' }))
  await waitFor(() => expect(screen.getByText('GL 6226 · Meals - Operations')).toBeInTheDocument())
  fireEvent.click(screen.getByRole('button', { name: 'Confirm GL recommendation' }))
  await waitFor(() => expect(screen.getByText(/GL review confirmed by FIN-2001/)).toBeInTheDocument())
})

test('payroll operator generates an ADP CSV for an approved expense', async () => {
  const receipt = {
    expense_id: 77, receipt_id: 77, original_filename: 'approved.png', mime_type: 'image/png',
    size_bytes: 100, sha256: 'c'.repeat(64), status: 'APPROVED',
    created_at: '2026-07-12T00:00:00Z', retention_until: '2026-08-11T00:00:00Z',
  }
  const generated = {
    id: 12, batch_key: 'expense-77-1', status: 'GENERATED', generated_by_employee_number: 'PAY-4001',
    file_name: 'meridian-adp-mock-expense-77-1.csv', request_fingerprint: 'f'.repeat(64), row_count: 1, total_amount: '90.00', currency: 'CAD',
    sha256: 'd'.repeat(64), schema_version: 'MERIDIAN-ADP-MOCK-1', download_count: 0, last_downloaded_at: null, created_at: '2026-07-12T00:00:00Z',
  }
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url.endsWith('/health/live')) return jsonResponse(health)
    if (url.endsWith('/health/ready')) return jsonResponse(readiness)
    if (url.endsWith('/system/info')) return jsonResponse({ ...system, phase: 'Phase 7 — governed ADP CSV export' })
    if (url.includes('/receipts')) return jsonResponse({ ...emptyList, items: [receipt], total: 1 })
    if (url.endsWith('/adp/exports') && init?.method === 'POST') return jsonResponse(generated, true, 201)
    return jsonResponse({}, false, 404)
  }))

  render(<App />)
  await waitFor(() => expect(screen.getByText('approved.png')).toBeInTheDocument())
  fireEvent.click(screen.getByRole('button', { name: 'Generate payroll CSV' }))
  await waitFor(() => expect(screen.getByText(/meridian-adp-mock-expense-77-1.csv generated/)).toBeInTheDocument())
})

test('posts an approved exported expense to mock NetSuite', async () => {
  const receipt = {
    expense_id: 88, receipt_id: 88, original_filename: 'posted.png', mime_type: 'image/png',
    size_bytes: 100, sha256: 'z'.repeat(64), status: 'APPROVED',
    created_at: '2026-07-12T00:00:00Z', retention_until: '2026-08-11T00:00:00Z',
  }
  const adp = {
    id: 12, batch_key: 'expense-88-adp-v1', request_fingerprint: 'f'.repeat(64), status: 'GENERATED',
    generated_by_employee_number: 'PAY-4001', file_name: 'meridian-adp-mock.csv', row_count: 1,
    total_amount: '90.00', currency: 'CAD', sha256: 'a'.repeat(64), schema_version: 'MERIDIAN-ADP-MOCK-1',
    download_count: 0, last_downloaded_at: null, created_at: '2026-07-12T00:00:00Z',
  }
  const posting = {
    id: 1, original_expense_id: 88, idempotency_key: 'expense-88-netsuite-v1', request_fingerprint: 'b'.repeat(64),
    status: 'POSTED', provider: 'mock-netsuite', adapter_version: '1', payload_schema_version: 'MERIDIAN-NETSUITE-MOCK-1',
    request_snapshot: {}, response_snapshot: {}, external_reference: 'NS-JE-000088', attempt_count: 1,
    error_code: null, error_message: null, posted_by_employee_number: 'ACC-5001', created_at: '2026-07-12T00:00:00Z',
    completed_at: '2026-07-12T00:00:01Z',
  }
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url.endsWith('/health/live')) return jsonResponse(health)
    if (url.endsWith('/health/ready')) return jsonResponse(readiness)
    if (url.endsWith('/system/info')) return jsonResponse(system)
    if (url.includes('/receipts')) return jsonResponse({ ...emptyList, items: [receipt], total: 1 })
    if (url.endsWith('/expenses/88/ocr')) return jsonResponse({}, false, 404)
    if (url.endsWith('/expenses/88/policy')) return jsonResponse({}, false, 404)
    if (url.endsWith('/expenses/88/gl')) return jsonResponse({}, false, 404)
    if (url.endsWith('/adp/exports') && init?.method === 'POST') return jsonResponse(adp, true, 201)
    if (url.endsWith('/expenses/88/netsuite/post') && init?.method === 'POST') return jsonResponse(posting, true, 201)
    return jsonResponse({}, false, 404)
  }))
  render(<App />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Generate payroll CSV' })).toBeInTheDocument())
  fireEvent.click(screen.getByRole('button', { name: 'Generate payroll CSV' }))
  await waitFor(() => expect(screen.getByRole('button', { name: 'Post to mock NetSuite' })).toBeInTheDocument())
  fireEvent.click(screen.getByRole('button', { name: 'Post to mock NetSuite' }))
  await waitFor(() => expect(screen.getByText(/POSTED · NS-JE-000088/)).toBeInTheDocument())
})
