import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, RotateCcw } from 'lucide-react'
import { apiRequest } from '../lib/api'
import { formatDate, humanizeLabel } from '../lib/format'
import type { ActionItemRecord, CommitmentRecord } from '../types'
import { ErrorBanner } from '../components/ErrorBanner'
import { LoadingState } from '../components/LoadingState'
import { StatusBadge } from '../components/StatusBadge'

export function TasksPage() {
  const [tab, setTab] = useState<'actions' | 'commitments'>('actions')
  const [statusFilter, setStatusFilter] = useState('')
  const [actions, setActions] = useState<ActionItemRecord[]>([])
  const [commitments, setCommitments] = useState<CommitmentRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    const qs = statusFilter ? `?status=${statusFilter}` : ''
    Promise.all([
      apiRequest<ActionItemRecord[]>(`/action-items${qs}`),
      apiRequest<CommitmentRecord[]>(`/commitments${qs}`),
    ])
      .then(([a, c]) => {
        setActions(a)
        setCommitments(c)
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load follow-ups.'))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter])

  const updateActionStatus = async (id: string, status: string) => {
    try {
      await apiRequest(`/action-items/${id}`, { method: 'PATCH', body: { status } })
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update action item.')
    }
  }

  const updateCommitmentStatus = async (id: string, status: string) => {
    try {
      await apiRequest(`/commitments/${id}`, { method: 'PATCH', body: { status } })
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update commitment.')
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-display font-semibold tracking-tight text-[#1a1714]">
          Follow-ups & Commitments
        </h1>
        <p className="text-sm text-[#5a5148]">
          Track every promise made to customers and every action item extracted from field visits.
        </p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-1">
          <button
            type="button"
            onClick={() => setTab('actions')}
            className={`rounded-lg px-4 py-1.5 text-sm font-semibold ${
              tab === 'actions' ? 'bg-[#1a1714] text-white' : 'text-[#5a5148]'
            }`}
          >
            Action Items ({actions.length})
          </button>
          <button
            type="button"
            onClick={() => setTab('commitments')}
            className={`rounded-lg px-4 py-1.5 text-sm font-semibold ${
              tab === 'commitments' ? 'bg-[#1a1714] text-white' : 'text-[#5a5148]'
            }`}
          >
            Commitments ({commitments.length})
          </button>
        </div>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-2 text-sm"
        >
          <option value="">All statuses</option>
          <option value="overdue">Overdue</option>
          <option value="pending">Pending</option>
          <option value="completed">Completed</option>
        </select>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}

      {loading ? (
        <LoadingState />
      ) : tab === 'actions' ? (
        actions.length === 0 ? (
          <div className="rounded-[14px] border border-dashed border-[rgba(26,23,20,0.22)] bg-[#fffdf8] py-12 text-center text-sm text-[#5a5148]">
            No action items found.
          </div>
        ) : (
          <div className="space-y-3">
            {actions.map((item) => (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4"
              >
                <div className="space-y-1 min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      to={`/visits/${item.visit_id}`}
                      className="font-bold text-sm text-[#1a1714] hover:text-[#d95314]"
                    >
                      {item.title}
                    </Link>
                    <StatusBadge value={item.priority} />
                    <StatusBadge value={item.status} />
                  </div>
                  <p className="text-xs text-[#5a5148]">
                    {item.customer_name || 'Customer'} · Responsible: {item.responsible_person} ·
                    Due: <strong className={item.status === 'overdue' ? 'text-[#cc241d]' : ''}>{formatDate(item.due_date)}</strong>
                  </p>
                </div>
                {item.status !== 'completed' ? (
                  <button
                    type="button"
                    onClick={() => void updateActionStatus(item.id, 'completed')}
                    className="inline-flex items-center gap-1.5 rounded-[12px] bg-[#427b58] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#356346]"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Complete
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => void updateActionStatus(item.id, 'pending')}
                    className="inline-flex items-center gap-1.5 rounded-[12px] border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3 py-1.5 text-xs font-medium text-[#5a5148] hover:bg-[#f7f3ec]"
                  >
                    <RotateCcw className="h-3.5 w-3.5" /> Reopen
                  </button>
                )}
              </div>
            ))}
          </div>
        )
      ) : commitments.length === 0 ? (
        <div className="rounded-[14px] border border-dashed border-[rgba(26,23,20,0.22)] bg-[#fffdf8] py-12 text-center text-sm text-[#5a5148]">
          No commitments found.
        </div>
      ) : (
        <div className="space-y-3">
          {commitments.map((c) => (
            <div
              key={c.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4"
            >
              <div className="space-y-1 min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-bold uppercase text-[#1a1714]">
                    {c.owner_type === 'employee' ? 'Our Promise' : 'Customer Promise'} · {humanizeLabel(c.commitment_type)}
                  </span>
                  <StatusBadge value={c.status} />
                  <StatusBadge value={c.confidence} />
                </div>
                <Link
                  to={`/visits/${c.visit_id}`}
                  className="block font-semibold text-sm text-[#1a1714] hover:text-[#d95314]"
                >
                  {c.description}
                </Link>
                <p className="text-xs text-[#5a5148]">
                  {c.customer_name || 'Customer'}
                  {c.amount_or_quantity ? ` · ${c.amount_or_quantity}` : ''} · Due:{' '}
                  <strong className={c.status === 'overdue' ? 'text-[#cc241d]' : ''}>
                    {formatDate(c.due_date)}
                  </strong>
                </p>
              </div>
              {c.status !== 'completed' ? (
                <button
                  type="button"
                  onClick={() => void updateCommitmentStatus(c.id, 'completed')}
                  className="inline-flex items-center gap-1.5 rounded-[12px] bg-[#427b58] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#356346]"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" /> Fulfilled
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => void updateCommitmentStatus(c.id, 'pending')}
                  className="inline-flex items-center gap-1.5 rounded-[12px] border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3 py-1.5 text-xs font-medium text-[#5a5148] hover:bg-[#f7f3ec]"
                >
                  <RotateCcw className="h-3.5 w-3.5" /> Reopen
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
