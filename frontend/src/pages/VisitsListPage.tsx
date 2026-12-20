import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Mic, Search } from 'lucide-react'
import { apiRequest } from '../lib/api'
import { formatDate, humanizeLabel } from '../lib/format'
import type { Customer, VisitListItem } from '../types'
import { ErrorBanner } from '../components/ErrorBanner'
import { LoadingState } from '../components/LoadingState'
import { StatusBadge } from '../components/StatusBadge'

export function VisitsListPage() {
  const [visits, setVisits] = useState<VisitListItem[]>([])
  const [customers, setCustomers] = useState<Customer[]>([])
  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [customerFilter, setCustomerFilter] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiRequest<Customer[]>('/customers').then(setCustomers).catch(() => {})
  }, [])

  useEffect(() => {
    const params = new URLSearchParams()
    if (query.trim()) params.set('q', query.trim())
    if (statusFilter) params.set('status', statusFilter)
    if (customerFilter) params.set('customer_id', customerFilter)
    if (dateFrom) params.set('date_from', dateFrom)
    if (dateTo) params.set('date_to', dateTo)

    setLoading(true)
    apiRequest<VisitListItem[]>(`/visits?${params.toString()}`)
      .then(setVisits)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load visits.'))
      .finally(() => setLoading(false))
  }, [query, statusFilter, customerFilter, dateFrom, dateTo])

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-display font-semibold tracking-tight text-[#1a1714]">Visit History</h1>
          <p className="text-sm text-[#5a5148]">Search and filter field visit reports and follow-up status.</p>
        </div>
        <Link
          to="/record"
          className="inline-flex items-center gap-2 rounded-[12px] bg-[#1a1714] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#1a1714]"
        >
          <Mic className="h-4 w-4" /> New Visit Note
        </Link>
      </div>

      {/* Filters */}
      <div className="grid gap-3 rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-[#5a5148]/75" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search customer, location, category..."
            className="w-full rounded-[12px] border border-[rgba(26,23,20,0.15)] py-2 pr-3 pl-9 text-sm focus:border-[#d95314] focus:outline-none"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-2 text-sm"
        >
          <option value="">All statuses</option>
          <option value="needs_review">Needs Review</option>
          <option value="confirmed">Confirmed</option>
          <option value="processing">Processing</option>
          <option value="draft">Draft</option>
          <option value="failed">Failed</option>
        </select>
        <select
          value={customerFilter}
          onChange={(e) => setCustomerFilter(e.target.value)}
          className="rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-2 text-sm"
        >
          <option value="">All customers</option>
          {customers.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <div className="flex gap-2">
          <input
            type="date"
            aria-label="Date from"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="w-1/2 rounded-[12px] border border-[rgba(26,23,20,0.15)] px-2 py-2 text-xs"
          />
          <input
            type="date"
            aria-label="Date to"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="w-1/2 rounded-[12px] border border-[rgba(26,23,20,0.15)] px-2 py-2 text-xs"
          />
        </div>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}

      {loading ? (
        <LoadingState label="Fetching visits..." />
      ) : visits.length === 0 ? (
        <div className="rounded-[14px] border border-dashed border-[rgba(26,23,20,0.22)] bg-[#fffdf8] py-12 text-center text-sm text-[#5a5148]">
          No visits match the current filters.
        </div>
      ) : (
        <div className="overflow-hidden rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8]">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#f7f3ec] text-xs font-semibold text-[#5a5148] uppercase border-b border-[rgba(26,23,20,0.15)]">
                <tr>
                  <th className="px-4 py-3">Customer / Site</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Executive</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Actions</th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-[rgba(26,23,20,0.09)]">
                {visits.map((v) => (
                  <tr key={v.id} className="hover:bg-[#f7f3ec]/70">
                    <td className="px-4 py-3">
                      <p className="font-semibold text-[#1a1714]">
                        {v.customer_name || 'Unassigned'}
                      </p>
                      <p className="text-xs text-[#5a5148] line-clamp-1 max-w-xs">
                        {v.summary_snippet || humanizeLabel(v.visit_category)}
                      </p>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-xs text-[#5a5148]">
                      {formatDate(v.visit_date)}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-xs text-[#5a5148]">
                      {v.executive_name}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1.5">
                        <StatusBadge value={v.status} />
                        {v.report_source_mode && v.report_source_mode !== 'openai_structured' && (
                          <StatusBadge value={v.report_source_mode} />
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-xs">
                      {v.overdue_count > 0 ? (
                        <span className="font-semibold text-[#cc241d]">{v.overdue_count} overdue</span>
                      ) : v.open_actions_count > 0 ? (
                        <span className="text-[#8a5d00] font-medium">{v.open_actions_count} open</span>
                      ) : (
                        <span className="text-[#5a5148]/75">None open</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        to={`/visits/${v.id}`}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-[#d95314] hover:underline"
                      >
                        Open <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
