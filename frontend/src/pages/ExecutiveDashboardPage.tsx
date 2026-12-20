import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  ClipboardCheck,
  FileText,
  Mic,
} from 'lucide-react'
import { apiRequest } from '../lib/api'
import { useAuth } from '../lib/auth'
import { formatDate, humanizeLabel } from '../lib/format'
import type { ExecutiveDashboardData } from '../types'
import { AiStatusBanner } from '../components/AiStatusBanner'
import { ErrorBanner } from '../components/ErrorBanner'
import { LoadingState } from '../components/LoadingState'
import { StatCard } from '../components/StatCard'
import { StatusBadge } from '../components/StatusBadge'

export function ExecutiveDashboardPage() {
  const { user } = useAuth()
  const [data, setData] = useState<ExecutiveDashboardData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    setError(null)
    apiRequest<ExecutiveDashboardData>('/dashboard/executive')
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load dashboard.'))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
  }, [])

  const markActionDone = async (id: string) => {
    try {
      await apiRequest(`/action-items/${id}`, {
        method: 'PATCH',
        body: { status: 'completed' },
      })
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update action item.')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-display font-semibold tracking-tight text-[#1a1714]">
            Welcome back, {user?.full_name.split(' ')[0]}
          </h1>
          <p className="mt-0.5 text-sm text-[#5a5148]">
            Record a quick Hinglish or English voice note after each visit — AI structures everything.
          </p>
        </div>
        <Link to="/record" className="sunao-btn-dark !py-3 !px-5 !text-sm">
          <Mic className="h-4 w-4 text-[#ff7a3a]" /> Record Visit Note
        </Link>
      </div>

      <AiStatusBanner />
      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}

      {loading ? (
        <LoadingState label="Loading your visit dashboard..." />
      ) : data ? (
        <>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-3">
            <StatCard label="Visits Today" value={data.total_visits_today} icon={CalendarClock} tone="navy" />
            <StatCard label="Reports Generated" value={data.reports_generated} icon={FileText} tone="blue" />
            <StatCard
              label="Pending Follow-ups"
              value={data.pending_follow_ups}
              icon={ClipboardCheck}
              tone="amber"
            />
            <StatCard
              label="Completed Follow-ups"
              value={data.completed_follow_ups}
              icon={CheckCircle2}
              tone="green"
            />
            <StatCard
              label="Open Commitments"
              value={data.outstanding_commitments}
              icon={CalendarClock}
              tone="amber"
            />
            <StatCard
              label="Overdue / Urgent"
              value={data.overdue_items}
              hint={data.needs_review_count > 0 ? `${data.needs_review_count} awaiting review` : undefined}
              icon={AlertTriangle}
              tone={data.overdue_items > 0 ? 'red' : 'green'}
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-5">
            {/* Recent Visits */}
            <section className="lg:col-span-3 rounded-[14px] border border-[rgba(26,23,20,0.14)] bg-[#fffdf8] p-5">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-base font-bold text-[#1a1714]">Recent Visits</h2>
                <Link to="/visits" className="text-xs font-semibold text-[#d95314] hover:underline">
                  View all →
                </Link>
              </div>
              {data.recent_visits.length === 0 ? (
                <div className="py-10 text-center">
                  <p className="text-sm text-[#5a5148]">No visits logged yet.</p>
                  <Link
                    to="/record"
                    className="mt-3 inline-flex items-center gap-1.5 rounded-[12px] bg-[#ff7a3a]/12 px-4 py-2 text-xs font-semibold text-[#d95314] hover:bg-[#ff7a3a]/20"
                  >
                    <Mic className="h-3.5 w-3.5" /> Record your first visit
                  </Link>
                </div>
              ) : (
                <div className="divide-y divide-[rgba(26,23,20,0.09)]">
                  {data.recent_visits.map((visit) => (
                    <Link
                      key={visit.id}
                      to={`/visits/${visit.id}`}
                      className="flex items-start justify-between gap-3 py-3 hover:bg-[#f7f3ec]/70 -mx-2 px-2 rounded-[12px] transition"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="font-semibold text-sm text-[#1a1714] truncate">
                            {visit.customer_name || 'Unassigned Customer'}
                          </p>
                          <StatusBadge value={visit.status} />
                        </div>
                        <p className="mt-0.5 text-xs text-[#5a5148]">
                          {formatDate(visit.visit_date)} · {humanizeLabel(visit.visit_category)}
                          {visit.executive_name ? ` · ${visit.executive_name}` : ''}
                        </p>
                        {visit.summary_snippet && (
                          <p className="mt-1 text-xs text-[#5a5148] line-clamp-1">
                            {visit.summary_snippet}
                          </p>
                        )}
                      </div>
                      <ArrowRight className="mt-1 h-4 w-4 shrink-0 text-[#5a5148]/75" />
                    </Link>
                  ))}
                </div>
              )}
            </section>

            {/* Urgent Action Items */}
            <section className="lg:col-span-2 rounded-[14px] border border-[rgba(26,23,20,0.14)] bg-[#fffdf8] p-5">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-base font-bold text-[#1a1714]">Urgent Action Items</h2>
                <Link to="/tasks" className="text-xs font-semibold text-[#d95314] hover:underline">
                  All tasks →
                </Link>
              </div>
              {data.urgent_action_items.length === 0 ? (
                <p className="py-10 text-center text-sm text-[#5a5148]/75">
                  All caught up — no urgent actions!
                </p>
              ) : (
                <div className="space-y-2.5">
                  {data.urgent_action_items.map((item) => (
                    <div
                      key={item.id}
                      className="rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#f7f3ec]/70 p-3 space-y-2"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <Link
                          to={`/visits/${item.visit_id}`}
                          className="text-sm font-semibold text-[#1a1714] hover:text-[#d95314]"
                        >
                          {item.title}
                        </Link>
                        <StatusBadge value={item.priority} />
                      </div>
                      <div className="flex items-center justify-between text-xs text-[#5a5148]">
                        <span>
                          {item.customer_name || 'Customer'} · Due {formatDate(item.due_date)}
                        </span>
                        <button
                          type="button"
                          onClick={() => void markActionDone(item.id)}
                          className="font-semibold text-[#427b58] hover:underline"
                        >
                          Mark done
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        </>
      ) : null}
    </div>
  )
}
