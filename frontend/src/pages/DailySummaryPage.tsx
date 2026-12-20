import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  CalendarDays,
  CheckCircle2,
  ClipboardList,
  Database,
  Package,
  Sparkles,
  Store,
} from 'lucide-react'
import { apiRequest } from '../lib/api'
import { todayIsoDate } from '../lib/format'
import { ErrorBanner } from '../components/ErrorBanner'
import { LoadingState } from '../components/LoadingState'
import { StatCard } from '../components/StatCard'
import { StatusBadge } from '../components/StatusBadge'

interface DailySummaryResponse {
  date_from: string
  date_to: string
  metrics: {
    total_visits: number
    completed_reports: number
    pending_reports: number
    confirmed_orders_count: number
    total_recorded_order_quantity: number
    payments_due_today_count: number
    upcoming_payments_count: number
    overdue_payments_count: number
    pending_follow_ups_count: number
    overdue_follow_ups_count: number
    complaints_count: number
    unvisited_customers_count: number
  }
  confirmed_orders: Array<{
    visit_id: string
    visit_date: string
    customer_name: string
    executive_name: string
    product: string
    quantity: string
    delivery_deadline: string
    status: string
  }>
  payments_due_today: Array<{ id: string; visit_id: string; customer_name: string; amount: string; due_date: string; status: string }>
  overdue_payments: Array<{ id: string; visit_id: string; customer_name: string; amount: string; due_date: string; status: string }>
  complaints: Array<{ visit_id: string; customer_name: string; executive_name: string; visit_date: string; complaint: string }>
  unvisited_customers: Array<{ customer_id: string; customer_name: string; city: string; assigned_executive: string; last_visit_date: string }>
  incomplete_reports: Array<{ visit_id: string; customer_name: string; executive_name: string; status: string; visit_date: string }>
  employee_overview: Array<{ employee_id: string; employee_name: string; visits: number; confirmed_reports: number; incomplete_reports: number; confirmed_orders: number }>
  verified_observations: string[]
  sunao_insights: {
    source_mode: 'ai_generated' | 'verified_db'
    headline: string
    observations: string[]
  }
}

function shiftDate(daysDelta: number): string {
  const d = new Date()
  d.setDate(d.getDate() + daysDelta)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export function DailySummaryPage() {
  const [dateFrom, setDateFrom] = useState(todayIsoDate())
  const [dateTo, setDateTo] = useState(todayIsoDate())
  const [data, setData] = useState<DailySummaryResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    setError(null)
    apiRequest<DailySummaryResponse>(
      `/analytics/daily-summary?date_from=${dateFrom}&date_to=${dateTo}&use_ai_insights=true`
    )
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : 'Unable to load daily summary.'))
      .finally(() => setLoading(false))
  }, [dateFrom, dateTo])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="sunao-kicker">Daily AI Business Summary</p>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-[#1a1714]">
            Operations Briefing
          </h1>
          <p className="text-sm text-[#5a5148]">
            Verified database statistics paired with concise observations from Sunao.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-[10px] border border-[rgba(26,23,20,0.18)] bg-[#fffdf8] p-0.5 text-xs">
            <button
              type="button"
              onClick={() => {
                const t = todayIsoDate()
                setDateFrom(t)
                setDateTo(t)
              }}
              className="rounded-[8px] px-2.5 py-1.5 font-semibold hover:bg-[#f7f3ec]"
            >
              Today
            </button>
            <button
              type="button"
              onClick={() => {
                setDateFrom(shiftDate(-6))
                setDateTo(todayIsoDate())
              }}
              className="rounded-[8px] px-2.5 py-1.5 font-semibold hover:bg-[#f7f3ec]"
            >
              7D
            </button>
            <button
              type="button"
              onClick={() => {
                setDateFrom(shiftDate(-29))
                setDateTo(todayIsoDate())
              }}
              className="rounded-[8px] px-2.5 py-1.5 font-semibold hover:bg-[#f7f3ec]"
            >
              30D
            </button>
          </div>
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="rounded-[10px] border border-[rgba(26,23,20,0.2)] bg-[#fffdf8] px-2.5 py-1.5 text-xs"
          />
          <span className="text-xs text-[#5a5148]">to</span>
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="rounded-[10px] border border-[rgba(26,23,20,0.2)] bg-[#fffdf8] px-2.5 py-1.5 text-xs"
          />
        </div>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}

      {loading ? (
        <LoadingState label="Compiling business briefing..." />
      ) : data ? (
        <>
          {/* Sunao's Business Insights (Distinguishing AI vs Verified DB) */}
          <section className="dark-surface rounded-[14px] bg-[#1b1916] p-6 text-[#ebdbb2] space-y-4 shadow-md">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="flex h-9 w-9 items-center justify-center rounded-[10px] bg-[#ff7a3a] text-[#1a1714]">
                  {data.sunao_insights.source_mode === 'ai_generated' ? (
                    <Sparkles className="h-5 w-5" />
                  ) : (
                    <Database className="h-5 w-5" />
                  )}
                </span>
                <div>
                  <h2 className="font-display text-xl font-semibold text-[#ebdbb2]">
                    Sunao’s Business Insights
                  </h2>
                  <p className="text-xs text-[#bdae93]">{data.sunao_insights.headline}</p>
                </div>
              </div>
              <span className="rounded-full bg-[#33302b] border border-[#ff7a3a]/60 px-3 py-1 font-mono text-[11px] text-[#ff7a3a]">
                {data.sunao_insights.source_mode === 'ai_generated'
                  ? 'AI Observations (DB-grounded)'
                  : 'Verified DB Statistics'}
              </span>
            </div>

            <ul className="sunao-diamond-list text-sm text-[#ebdbb2]/95">
              {data.sunao_insights.observations.map((obs, i) => (
                <li key={i}>
                  <span>{obs}</span>
                </li>
              ))}
            </ul>
          </section>

          {/* Verified KPI Strip */}
          <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
            <StatCard
              label="Total Visits"
              value={data.metrics.total_visits}
              hint={`${data.metrics.completed_reports} confirmed · ${data.metrics.pending_reports} pending`}
              icon={ClipboardList}
              tone="navy"
            />
            <StatCard
              label="Confirmed Orders"
              value={data.metrics.confirmed_orders_count}
              hint={`Recorded qty: ${data.metrics.total_recorded_order_quantity}`}
              icon={Package}
              tone="green"
            />
            <StatCard
              label="Payments Due / Overdue"
              value={`${data.metrics.payments_due_today_count} / ${data.metrics.overdue_payments_count}`}
              hint={`${data.metrics.upcoming_payments_count} upcoming`}
              icon={AlertTriangle}
              tone={data.metrics.overdue_payments_count > 0 ? 'red' : 'amber'}
            />
            <StatCard
              label="Unvisited (10d+)"
              value={data.metrics.unvisited_customers_count}
              hint={`${data.metrics.complaints_count} complaint(s)`}
              icon={Store}
              tone={data.metrics.complaints_count > 0 ? 'amber' : 'blue'}
            />
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            {/* Confirmed Orders */}
            <section className="sunao-card p-5 space-y-3">
              <h3 className="flex items-center gap-2 text-sm font-bold text-[#1a1714]">
                <CheckCircle2 className="h-4 w-4 text-[#427b58]" /> Confirmed Orders
              </h3>
              {data.confirmed_orders.length === 0 ? (
                <p className="text-xs text-[#5a5148] italic">No confirmed orders in this date range.</p>
              ) : (
                <div className="divide-y divide-[rgba(26,23,20,0.09)]">
                  {data.confirmed_orders.map((o, i) => (
                    <Link key={i} to={`/visits/${o.visit_id}`} className="flex items-center justify-between gap-2 py-2.5 text-xs hover:bg-[#f7f3ec] -mx-2 px-2 rounded-lg">
                      <div>
                        <p className="font-semibold text-[#1a1714]">{o.customer_name}</p>
                        <p className="text-[#5a5148]">{o.product} · {o.executive_name}</p>
                      </div>
                      <div className="text-right font-mono">
                        <p className="font-semibold text-[#427b58]">{o.quantity}</p>
                        <p className="text-[11px] text-[#5a5148]">Due: {o.delivery_deadline}</p>
                      </div>
                    </Link>
                  ))}
                </div>
              )}
            </section>

            {/* Payments Due & Overdue */}
            <section className="sunao-card p-5 space-y-3">
              <h3 className="flex items-center gap-2 text-sm font-bold text-[#7f1a16]">
                <CalendarDays className="h-4 w-4 text-[#cc241d]" /> Overdue & Due-Today Payments
              </h3>
              {[...data.overdue_payments, ...data.payments_due_today].length === 0 ? (
                <p className="text-xs text-[#5a5148] italic">No overdue or due-today payments.</p>
              ) : (
                <div className="divide-y divide-[rgba(26,23,20,0.09)]">
                  {[...data.overdue_payments, ...data.payments_due_today].map((p) => (
                    <Link key={p.id} to={`/visits/${p.visit_id}`} className="flex items-center justify-between gap-2 py-2.5 text-xs hover:bg-[#f7f3ec] -mx-2 px-2 rounded-lg">
                      <div>
                        <p className="font-semibold text-[#1a1714]">{p.customer_name}</p>
                        <p className="font-mono text-[#5a5148]">{p.amount}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[11px] text-[#5a5148]">{p.due_date}</span>
                        <StatusBadge value={p.status} />
                      </div>
                    </Link>
                  ))}
                </div>
              )}
            </section>

            {/* Unvisited Customers */}
            <section className="sunao-card p-5 space-y-3">
              <h3 className="text-sm font-bold text-[#1a1714]">Unvisited Customers (10+ days)</h3>
              {data.unvisited_customers.length === 0 ? (
                <p className="text-xs text-[#5a5148] italic">All customers visited recently.</p>
              ) : (
                <div className="divide-y divide-[rgba(26,23,20,0.09)]">
                  {data.unvisited_customers.slice(0, 8).map((c) => (
                    <Link key={c.customer_id} to={`/customers/${c.customer_id}`} className="flex items-center justify-between gap-2 py-2 text-xs hover:bg-[#f7f3ec] -mx-2 px-2 rounded-lg">
                      <div>
                        <p className="font-semibold text-[#1a1714]">{c.customer_name}</p>
                        <p className="text-[#5a5148]">{c.city} · Owner: {c.assigned_executive}</p>
                      </div>
                      <span className="font-mono text-[11px] text-[#b5410e]">{c.last_visit_date}</span>
                    </Link>
                  ))}
                </div>
              )}
            </section>

            {/* Incomplete Reports */}
            <section className="sunao-card p-5 space-y-3">
              <h3 className="text-sm font-bold text-[#1a1714]">Incomplete / Unconfirmed Reports</h3>
              {data.incomplete_reports.length === 0 ? (
                <p className="text-xs text-[#5a5148] italic">Every logged report is confirmed.</p>
              ) : (
                <div className="divide-y divide-[rgba(26,23,20,0.09)]">
                  {data.incomplete_reports.map((r) => (
                    <Link key={r.visit_id} to={`/visits/${r.visit_id}`} className="flex items-center justify-between gap-2 py-2 text-xs hover:bg-[#f7f3ec] -mx-2 px-2 rounded-lg">
                      <div>
                        <p className="font-semibold text-[#1a1714]">{r.customer_name}</p>
                        <p className="text-[#5a5148]">{r.executive_name} · {r.visit_date}</p>
                      </div>
                      <StatusBadge value={r.status} />
                    </Link>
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
