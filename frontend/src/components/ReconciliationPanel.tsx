import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, GitCompareArrows, Loader2 } from 'lucide-react'
import { apiRequest } from '../lib/api'
import { ErrorBanner } from './ErrorBanner'

export interface SelectedReconciliationDecision {
  id: string
  operation:
    | 'fulfill_commitment'
    | 'partial_payment'
    | 'reschedule_deadline'
    | 'cancel_commitment'
  entity_id: string
  related_task_id: string | null
  expected_status: string | null
  expected_amount_paise: number | null
}

interface ReconciliationProposal {
  id: string
  operation:
    | 'fulfill_commitment'
    | 'partial_payment'
    | 'reschedule_deadline'
    | 'cancel_commitment'
    | 'flag_ambiguous'
  entity_type: string
  entity_id: string
  related_task_id: string | null
  title: string
  reason: string
  before: Record<string, unknown>
  after: Record<string, unknown>
  requires_manual_choice: boolean
}

interface ProposalsResponse {
  customer_id: string | null
  customer_name: string | null
  open_commitments_checked: number
  open_tasks_checked: number
  proposals: ReconciliationProposal[]
  already_reconciled?: Array<{
    id: string
    operation: string
    new_amount: string | null
    new_status: string
  }>
  note: string | null
}

export function ReconciliationPanel({
  visitId,
  customerId,
  hasReport,
  refreshKey = 0,
  onSelectionChange,
}: {
  visitId: string
  customerId: string | null
  hasReport: boolean
  refreshKey?: number
  onSelectionChange: (decisions: SelectedReconciliationDecision[]) => void
}) {
  const [data, setData] = useState<ProposalsResponse | null>(null)
  const [selected, setSelected] = useState<Record<string, boolean>>({})
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const emitSelection = useCallback(
    (proposals: ReconciliationProposal[], sel: Record<string, boolean>) => {
      const decisions: SelectedReconciliationDecision[] = proposals
        .filter((p) => sel[p.id] && !p.requires_manual_choice && p.operation !== 'flag_ambiguous')
        .map((p) => ({
          id: p.id,
          operation: p.operation as SelectedReconciliationDecision['operation'],
          entity_id: p.entity_id,
          related_task_id: p.related_task_id,
          expected_status: typeof p.before.status === 'string' ? p.before.status : null,
          expected_amount_paise:
            typeof p.before.amount_paise === 'number' ? p.before.amount_paise : null,
        }))
      onSelectionChange(decisions)
    },
    [onSelectionChange]
  )

  const load = useCallback(async () => {
    if (!customerId || !hasReport) {
      setData(null)
      onSelectionChange([])
      return
    }
    setLoading(true)
    setError(null)
    try {
      const res = await apiRequest<ProposalsResponse>(
        `/visits/${visitId}/reconciliation-proposals?customer_id=${encodeURIComponent(customerId)}`
      )
      setData(res)
      const defaults: Record<string, boolean> = {}
      for (const p of res.proposals) {
        defaults[p.id] = !p.requires_manual_choice
      }
      setSelected(defaults)
      emitSelection(res.proposals, defaults)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to check cross-visit history.')
      onSelectionChange([])
    } finally {
      setLoading(false)
    }
  }, [visitId, customerId, hasReport, emitSelection, onSelectionChange])

  useEffect(() => {
    void load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visitId, customerId, hasReport, refreshKey])

  if (!customerId || !hasReport) return null
  if (loading) {
    return (
      <div className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#f7f3ec] p-4 flex items-center gap-2 text-xs text-[#5a5148]">
        <Loader2 className="h-3.5 w-3.5 animate-spin" /> Checking prior open commitments &amp; tasks...
      </div>
    )
  }
  if (!data || (data.proposals.length === 0 && !(data.already_reconciled || []).length)) return null

  const applicableCount = data.proposals.filter(
    (p) => selected[p.id] && !p.requires_manual_choice
  ).length

  return (
    <section className="rounded-[14px] border border-[#458588]/35 bg-[#f4faf9] p-4 sm:p-5 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <GitCompareArrows className="h-4 w-4 text-[#458588]" />
          <div>
            <h3 className="text-sm font-bold text-[#1a1714]">
              Cross-Visit Reconciliation Proposals ({data.customer_name})
            </h3>
            <p className="text-[11px] text-[#5a5148]">
              Checked {data.open_commitments_checked} open commitment(s) and{' '}
              {data.open_tasks_checked} open task(s).{' '}
              <strong>Nothing changes until you click Confirm Report below</strong> — updates apply atomically in one transaction.
            </p>
          </div>
        </div>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}

      {(data.already_reconciled || []).length > 0 && (
        <div className="rounded-[10px] border border-[#689d6a]/30 bg-[#689d6a]/10 px-3 py-2 text-[11px] text-[#2d573d]">
          Already reconciled from this visit:{' '}
          {(data.already_reconciled || []).map((ev) => `${ev.operation} (${ev.new_amount || ev.new_status})`).join(', ')}.
        </div>
      )}

      {data.proposals.length > 0 && (
        <div className="space-y-2">
          {data.proposals.map((p) => (
            <div
              key={p.id}
              className={`rounded-[10px] border p-3 text-xs space-y-1 ${
                p.requires_manual_choice
                  ? 'border-[#d79921]/45 bg-[#fbf3df]'
                  : 'border-[rgba(26,23,20,0.14)] bg-[#fffdf8]'
              }`}
            >
              <label className="flex items-start gap-2.5 cursor-pointer">
                {p.requires_manual_choice ? (
                  <AlertTriangle className="h-4 w-4 shrink-0 text-[#b57614] mt-0.5" />
                ) : (
                  <input
                    type="checkbox"
                    checked={Boolean(selected[p.id])}
                    onChange={(e) => {
                      const next = { ...selected, [p.id]: e.target.checked }
                      setSelected(next)
                      emitSelection(data.proposals, next)
                    }}
                    className="mt-0.5 rounded border-[rgba(26,23,20,0.25)] text-[#427b58]"
                  />
                )}
                <div className="min-w-0 flex-1 space-y-0.5">
                  <p className="font-semibold text-[#1a1714]">{p.title}</p>
                  <p className="text-[#5a5148]">{p.reason}</p>
                </div>
              </label>
            </div>
          ))}
          <p className="text-[11px] font-medium text-[#2c5e60]">
            {applicableCount > 0
              ? `${applicableCount} update(s) queued to apply atomically with report confirmation.`
              : 'No cross-visit updates selected (prior commitments will remain unchanged).'}
          </p>
        </div>
      )}
    </section>
  )
}
