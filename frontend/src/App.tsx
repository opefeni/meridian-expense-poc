import type { ApprovalRequest } from './types/approval'
import type { AdpExport } from './types/adp'
import { FormEvent, useEffect, useState } from 'react'
import { api } from './api/client'
import type { GlRecommendation } from './types/gl'
import type { OcrConfirmation, OcrResult } from './types/ocr'
import type { NetSuitePosting } from './types/netsuite'
import type { PolicyEvaluation } from './types/policy'
import type { Receipt } from './types/receipts'
import type { HealthResponse, ReadinessResponse, SystemInfoResponse } from './types/system'
import './styles.css'

export default function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [ready, setReady] = useState<ReadinessResponse | null>(null)
  const [info, setInfo] = useState<SystemInfoResponse | null>(null)
  const [receipts, setReceipts] = useState<Receipt[]>([])
  const [ocr, setOcr] = useState<Record<number, OcrResult>>({})
  const [policies, setPolicies] = useState<Record<number, PolicyEvaluation>>({})
  const [glRecommendations, setGlRecommendations] = useState<Record<number, GlRecommendation>>({})
  const [approvals, setApprovals] = useState<Record<number, ApprovalRequest>>({})
  const [adpExports, setAdpExports] = useState<Record<number, AdpExport>>({})
  const [netSuitePostings, setNetSuitePostings] = useState<Record<number, NetSuitePosting>>({})
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<number | null>(null)

  const hydrateOcr = async (items: Receipt[]) => {
    const candidates = items.filter((item) => item.status !== 'UPLOADED')
    const entries = await Promise.all(
      candidates.map(async (item) => {
        try {
          return [item.expense_id, await api.getOcr(item.expense_id)] as const
        } catch {
          return null
        }
      }),
    )
    const hydrated = Object.fromEntries(
      entries.filter((entry): entry is readonly [number, OcrResult] => entry !== null),
    )
    setOcr((current) => ({ ...current, ...hydrated }))
  }

  const hydratePolicies = async (items: Receipt[]) => {
    const candidates = items.filter((item) => ['POLICY_CHECKED', 'POLICY_REVIEW_REQUIRED'].includes(item.status))
    const entries = await Promise.all(
      candidates.map(async (item) => {
        try {
          return [item.expense_id, await api.getPolicy(item.expense_id)] as const
        } catch {
          return null
        }
      }),
    )
    const hydrated = Object.fromEntries(
      entries.filter((entry): entry is readonly [number, PolicyEvaluation] => entry !== null),
    )
    setPolicies((current) => ({ ...current, ...hydrated }))
  }

  const hydrateGl = async (items: Receipt[]) => {
    const candidates = items.filter((item) => ['POLICY_CHECKED', 'GL_ASSIGNED'].includes(item.status))
    const entries = await Promise.all(candidates.map(async (item) => {
      try { return [item.expense_id, await api.getGl(item.expense_id)] as const } catch { return null }
    }))
    setGlRecommendations((current) => ({ ...current, ...Object.fromEntries(entries.filter((entry): entry is readonly [number, GlRecommendation] => entry !== null)) }))
  }



  const refreshReceipts = async () => {
    const response = await api.receipts()
    setReceipts(response.items)
    await Promise.all([hydrateOcr(response.items), hydratePolicies(response.items), hydrateGl(response.items)])
  }

  const pollOcr = async (expenseId: number): Promise<OcrResult> => {
    for (let attempt = 0; attempt < 20; attempt += 1) {
      const result = await api.getOcr(expenseId)
      if (!['PENDING', 'PROCESSING'].includes(result.status)) return result
      await new Promise((resolve) => window.setTimeout(resolve, 250))
    }
    throw new Error('OCR did not complete within the expected time')
  }

  useEffect(() => {
    Promise.all([api.health(), api.readiness(), api.systemInfo(), api.receipts()])
      .then(([healthResponse, readinessResponse, systemInfo, receiptResponse]) => {
        setHealth(healthResponse)
        setReady(readinessResponse)
        setInfo(systemInfo)
        setReceipts(receiptResponse.items)
        void Promise.all([hydrateOcr(receiptResponse.items), hydratePolicies(receiptResponse.items), hydrateGl(receiptResponse.items)])
      })
      .catch((reason: unknown) =>
        setError(reason instanceof Error ? reason.message : 'Unable to connect'),
      )
  }, [])

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError(null)
    const form = event.currentTarget
    const input = form.elements.namedItem('receipt') as HTMLInputElement
    const file = input.files?.[0]
    if (!file) return
    try {
      await api.uploadReceipt(file)
      form.reset()
      await refreshReceipts()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Upload failed')
    }
  }

  const runOcr = async (expenseId: number) => {
    setBusy(expenseId)
    setError(null)
    try {
      const queued = await api.runOcr(expenseId)
      setOcr((current) => ({ ...current, [expenseId]: queued }))
      const result = ['PENDING', 'PROCESSING'].includes(queued.status) ? await pollOcr(expenseId) : queued
      setOcr((current) => ({ ...current, [expenseId]: result }))
      if (result.status === 'FAILED') throw new Error(result.error_message ?? 'OCR failed')
      await refreshReceipts()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'OCR failed')
    } finally {
      setBusy(null)
    }
  }

  const confirm = async (event: FormEvent<HTMLFormElement>, expenseId: number) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const payload: OcrConfirmation = {
      vendor: String(form.get('vendor')),
      expense_date: String(form.get('expense_date')),
      amount: String(form.get('amount')),
      currency: String(form.get('currency')),
      tax_amount: form.get('tax_amount') ? String(form.get('tax_amount')) : null,
      category: String(form.get('category')),
    }
    setBusy(expenseId)
    try {
      const result = await api.confirmOcr(expenseId, payload)
      setOcr((current) => ({ ...current, [expenseId]: result }))
      await refreshReceipts()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Confirmation failed')
    } finally {
      setBusy(null)
    }
  }


  const evaluatePolicy = async (expenseId: number) => {
    setBusy(expenseId)
    setError(null)
    try {
      const result = await api.evaluatePolicy(expenseId)
      setPolicies((current) => ({ ...current, [expenseId]: result }))
      await refreshReceipts()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Policy evaluation failed')
    } finally {
      setBusy(null)
    }
  }


  const recommendGl = async (expenseId: number) => {
    setBusy(expenseId)
    setError(null)
    try {
      const result = await api.recommendGl(expenseId)
      setGlRecommendations((current) => ({ ...current, [expenseId]: result }))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'GL recommendation failed')
    } finally { setBusy(null) }
  }

  const reviewGl = async (expenseId: number, action: 'CONFIRM' | 'REJECT') => {
    setBusy(expenseId)
    setError(null)
    try {
      const result = await api.reviewGl(expenseId, action, undefined, action === 'REJECT' ? 'Finance reviewer rejected mapping' : undefined)
      setGlRecommendations((current) => ({ ...current, [expenseId]: result }))
      await refreshReceipts()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'GL review failed')
    } finally { setBusy(null) }
  }

  const routeApproval = async (expenseId: number) => {
    setBusy(expenseId)
    try {
      const result = await api.routeApproval(expenseId)
      setApprovals((current) => ({ ...current, [expenseId]: result }))
      await refreshReceipts()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Approval routing failed') }
    finally { setBusy(null) }
  }

  const decideApproval = async (expenseId: number, action: 'APPROVE' | 'REJECT') => {
    setBusy(expenseId)
    try {
      const result = await api.decideApproval(expenseId, action, action === 'REJECT' ? 'Manager rejected the expense' : undefined)
      setApprovals((current) => ({ ...current, [expenseId]: result }))
      await refreshReceipts()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Approval decision failed') }
    finally { setBusy(null) }
  }

  const generateAdp = async (expenseId: number) => {
    setBusy(expenseId)
    setError(null)
    try {
      const result = await api.generateAdp(expenseId)
      setAdpExports((current) => ({ ...current, [expenseId]: result }))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Payroll CSV export failed')
    } finally { setBusy(null) }
  }



  const postNetSuite = async (expenseId: number) => {
    setBusy(expenseId)
    setError(null)
    try {
      const result = await api.postNetSuite(expenseId)
      setNetSuitePostings((current) => ({ ...current, [expenseId]: result }))
      await refreshReceipts()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'NetSuite posting failed')
    } finally {
      setBusy(null)
    }
  }

  const recoverNetSuite = async (expenseId: number, action: 'retry' | 'reconcile') => {
    setBusy(expenseId)
    setError(null)
    try {
      const result = action === 'retry'
        ? await api.retryNetSuite(expenseId)
        : await api.reconcileNetSuite(expenseId)
      setNetSuitePostings((current) => ({ ...current, [expenseId]: result }))
      await refreshReceipts()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'NetSuite recovery failed')
    } finally {
      setBusy(null)
    }
  }

  const connected = health?.status === 'ok' && ready?.status === 'ready'

  return (
    <main className="shell">
      <header className="hero">
        <p className="eyebrow">Forward Deployed Engineer POC</p>
        <h1>Meridian Expense Platform</h1>
        <p className="subtitle">Receipt ingestion through approval, payroll export, and mock NetSuite posting.</p>
      </header>
      <section className="status-card">
        <strong>{connected ? 'Backend and database ready' : error ?? 'Connecting…'}</strong>
        <span>{info?.phase ?? 'Phase 8'}</span>
      </section>
      <section className="upload-panel">
        <div><p className="eyebrow dark">Phase 8</p><h2>Upload a receipt</h2></div>
        <form onSubmit={submit}>
          <input name="receipt" aria-label="Receipt file" type="file" accept="image/jpeg,image/png,application/pdf" required />
          <button>Upload receipt</button>
        </form>
      </section>
      {error && <p className="error" role="alert">{error}</p>}
      <section>
        <h2>Expense review and policy queue</h2>
        <div className="receipt-grid">
          {receipts.length === 0 && <p>No receipts uploaded yet.</p>}
          {receipts.map((receipt) => {
            const result = ocr[receipt.expense_id]
            const policy = policies[receipt.expense_id]
            const gl = glRecommendations[receipt.expense_id]
            return (
              <article className="receipt-card" key={receipt.receipt_id}>
                <div><strong>{receipt.original_filename}</strong><span>{receipt.status.replaceAll('_', ' ')}</span></div>
                {!result && receipt.status === 'UPLOADED' && (
                  <button disabled={busy === receipt.expense_id} onClick={() => void runOcr(receipt.expense_id)}>
                    {busy === receipt.expense_id ? 'Extracting…' : 'Run OCR'}
                  </button>
                )}
                {result && ['PENDING', 'PROCESSING'].includes(result.status) && <p>OCR {result.status.toLowerCase()}…</p>}
                {result?.status === 'FAILED' && <p className="error" role="alert">{result.error_message ?? 'OCR failed'}</p>}
                {result && result.status === 'COMPLETED' && (
                  <form className="review-form" onSubmit={(event) => void confirm(event, receipt.expense_id)}>
                    <label>Vendor<input name="vendor" defaultValue={result.vendor ?? ''} required /></label>
                    <label>Date<input name="expense_date" type="date" defaultValue={result.expense_date ?? ''} required /></label>
                    <label>Amount<input name="amount" type="number" step="0.01" defaultValue={result.amount ?? ''} required /></label>
                    <label>Currency<input name="currency" defaultValue={result.currency} maxLength={3} required /></label>
                    <label>Tax<input name="tax_amount" type="number" step="0.01" defaultValue={result.tax_amount ?? ''} /></label>
                    <label>Category<input name="category" defaultValue={result.category ?? ''} required /></label>
                    <p>Overall confidence: {Math.round(result.confidence * 100)}%</p>
                    <small>Provider: {result.provider} · {result.latency_ms ?? 0} ms</small>
                    {result.prompt_injection_detected && <small>Potential instruction-like text was isolated as receipt data.</small>}
                    {result.warnings.map((warning) => <small key={warning}>{warning}</small>)}
                    <button disabled={busy === receipt.expense_id}>Confirm extracted data</button>
                  </form>
                )}
                {result?.status === 'CONFIRMED' && receipt.status === 'EMPLOYEE_CONFIRMED' && (
                  <div className="policy-actions">
                    <p className="confirmed">Employee confirmed</p>
                    <button
                      disabled={busy === receipt.expense_id}
                      onClick={() => void evaluatePolicy(receipt.expense_id)}
                    >
                      {busy === receipt.expense_id ? 'Evaluating…' : 'Evaluate policy'}
                    </button>
                  </div>
                )}
                {policy && (
                  <section className={`policy-result ${policy.decision.toLowerCase()}`}>
                    <strong>{policy.decision.replaceAll('_', ' ')}</strong>
                    <p>
                      {policy.expense_amount} {policy.currency}
                      {policy.limit_amount ? ` against ${policy.limit_amount} ${policy.currency} limit` : ''}
                    </p>
                    {policy.reason_codes.map((code) => <small key={code}>Reason code: {code}</small>)}
                    {policy.reasons.map((reason) => <small key={reason}>{reason}</small>)}
                    {policy.policy_code && <small>Policy {policy.policy_code} v{policy.policy_version}</small>}
                    {policy.processing_hold ? (
                      <small role="status">Manual review hold — downstream processing blocked</small>
                    ) : (
                      <small>
                        {policy.approval_required ? 'Approval routing required' : 'No policy approval required'}
                      </small>
                    )}
                  </section>
                )}
                {policy?.downstream_allowed && receipt.status === 'POLICY_CHECKED' && !gl && (
                  <button disabled={busy === receipt.expense_id} onClick={() => void recommendGl(receipt.expense_id)}>
                    {busy === receipt.expense_id ? 'Recommending…' : 'Recommend GL account'}
                  </button>
                )}
                {gl && (
                  <section className="gl-result">
                    <strong>GL {gl.recommended_code} · {gl.recommended_name}</strong>
                    <p>{Math.round(Number(gl.match_score) * 100)}% match score · {gl.category}</p>
                    {gl.reason_codes.map((code) => <small key={code}>Reason code: {code}</small>)}
                    {gl.reasons.map((reason) => <small key={reason}>{reason}</small>)}
                    {gl.status === 'PROPOSED' ? (
                      <button disabled={busy === receipt.expense_id} onClick={() => void reviewGl(receipt.expense_id, 'CONFIRM')}>
                        Confirm GL recommendation
                      </button>
                    ) : <small role="status">GL review {gl.status.toLowerCase()} by {gl.reviewed_by}</small>}
                  </section>
                )}
                {receipt.status === 'GL_ASSIGNED' && !approvals[receipt.expense_id] && (
                  <button disabled={busy === receipt.expense_id} onClick={() => void routeApproval(receipt.expense_id)}>Route approval</button>
                )}
                {approvals[receipt.expense_id] && (
                  <section className="policy-result">
                    <strong>Approval {approvals[receipt.expense_id].status.replaceAll('_', ' ')}</strong>
                    <p>Route: {approvals[receipt.expense_id].route_code}</p>
                    {approvals[receipt.expense_id].status === 'PENDING' && (
                      <div className="policy-actions">
                        <button disabled={busy === receipt.expense_id} onClick={() => void decideApproval(receipt.expense_id, 'APPROVE')}>Manager approve</button>
                        <button disabled={busy === receipt.expense_id} onClick={() => void decideApproval(receipt.expense_id, 'REJECT')}>Manager reject</button>
                      </div>
                    )}
                  </section>
                )}
                {receipt.status === 'APPROVED' && (
                  <>
                    <section className="policy-result">
                      <strong>Payroll reimbursement export</strong>
                      {!adpExports[receipt.expense_id] ? (
                        <button disabled={busy === receipt.expense_id} onClick={() => void generateAdp(receipt.expense_id)}>Generate payroll CSV</button>
                      ) : (
                        <>
                          <small role="status">{adpExports[receipt.expense_id].file_name} generated · SHA-256 {adpExports[receipt.expense_id].sha256.slice(0, 12)}…</small>
                          <a href={`/api/v1/adp/exports/${adpExports[receipt.expense_id].id}/download`} download={adpExports[receipt.expense_id].file_name}>Download payroll CSV</a>
                        </>
                      )}
                    </section>
                    {adpExports[receipt.expense_id] && (
                      <section className="policy-result">
                        <strong>Mock NetSuite posting</strong>
                        {!netSuitePostings[receipt.expense_id] ? (
                          <button disabled={busy === receipt.expense_id} onClick={() => void postNetSuite(receipt.expense_id)}>Post to mock NetSuite</button>
                        ) : (
                          <>
                            <small role="status">{netSuitePostings[receipt.expense_id].status} · {netSuitePostings[receipt.expense_id].external_reference ?? netSuitePostings[receipt.expense_id].error_code}</small>
                            {netSuitePostings[receipt.expense_id].status === 'FAILED' && (
                              <button disabled={busy === receipt.expense_id} onClick={() => void recoverNetSuite(receipt.expense_id, 'retry')}>Retry failed posting</button>
                            )}
                            {netSuitePostings[receipt.expense_id].status === 'UNCERTAIN' && (
                              <button disabled={busy === receipt.expense_id} onClick={() => void recoverNetSuite(receipt.expense_id, 'reconcile')}>Reconcile uncertain posting</button>
                            )}
                          </>
                        )}
                      </section>
                    )}
                  </>
                )}
              </article>
            )
          })}
        </div>
      </section>
    </main>
  )
}
