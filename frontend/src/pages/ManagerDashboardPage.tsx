import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  ClipboardList,
  Lightbulb,
  TrendingUp,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { apiRequest } from '../lib/api'
import { formatDate, humanizeLabel } from '../lib/format'
import type { ManagerDashboardData } from '../types'
import { EffortAndExportPanel } from '../components/EffortAndExportPanel'
import { ErrorBanner } from '../components/ErrorBanner'
import { LoadingState } from '../components/LoadingState'
import { StatCard } from '../components/StatCard'

const PIE_COLORS = ['#ff7a3a', '#1a1714', '#427b58', '#d79921', '#458588', '#b16286']

export function ManagerDashboardPage() {
  const [days, setDays] = useState(30)
  const [data, setData] = useState<ManagerDashboardData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    setError(null)
    apiRequest<ManagerDashboardData>(`/dashboard/manager?days=${days}`)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : 'Unable to load team analytics.'))
      .finally(() => setLoading(false))
  }, [days])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-display font-semibold tracking-tight text-[#1a1714]">
            Manager Team Analytics
          </h1>
          <p className="text-sm text-[#5a5148]">
            Track team visit velocity, overdue commitments, opportunities, and customer complaints.
          </p>
        </div>
        <select
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          className="rounded-[12px] border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3.5 py-2 text-sm font-medium"
        >
          <option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
          <option value={90}>Last 90 days</option>
        </select>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}

      {loading ? (
        <LoadingState label="Computing team insights..." />
      ) : data ? (
        <>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
            <StatCard
              label="Total Team Visits"
              value={data.total_team_visits}
              hint={`${data.confirmed_reports} confirmed`}
              icon={ClipboardList}
              tone="navy"
            />
            <StatCard
              label="Overdue Follow-ups"
              value={data.overdue_follow_ups}
              hint={`${data.pending_commitments} open commitments`}
              icon={AlertTriangle}
              tone={data.overdue_follow_ups > 0 ? 'red' : 'green'}
            />
            <StatCard
              label="Sales Opportunities"
              value={data.sales_opportunities_count}
              icon={TrendingUp}
              tone="blue"
            />
            <StatCard
              label="Complaints & Warnings"
              value={data.customer_complaints_count}
              hint={`${data.completed_action_items} actions done`}
              icon={CheckCircle2}
              tone={data.customer_complaints_count > 0 ? 'amber' : 'green'}
            />
          </div>

          {/* Charts */}
          <div className="grid gap-6 lg:grid-cols-3">
            <section className="lg:col-span-2 rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-5">
              <div className="flex items-center gap-2 mb-4">
                <BarChart3 className="h-4 w-4 text-[#1a1714]" />
                <h2 className="text-sm font-bold text-[#1a1714]">Daily Visit Activity (Last 14 days)</h2>
              </div>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.daily_trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e3dbcd" />
                    <XAxis
                      dataKey="date"
                      tick={{ fontSize: 11, fill: '#5a5148' }}
                      tickFormatter={(val: string) => val.slice(5)}
                    />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#5a5148' }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#fffdf8',
                        borderColor: 'rgba(26,23,20,0.18)',
                        borderRadius: '10px',
                        fontSize: '12px',
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="total_visits" name="Total Visits" fill="#1a1714" radius={[4, 4, 0, 0]} />
                    <Bar
                      dataKey="confirmed_visits"
                      name="Confirmed"
                      fill="#ff7a3a"
                      radius={[4, 4, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-5">
              <h2 className="text-sm font-bold text-[#1a1714] mb-4">Visits by Category</h2>
              {data.category_breakdown.length === 0 ? (
                <p className="text-sm text-[#5a5148]/75 py-16 text-center">No visits in range</p>
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={data.category_breakdown.map((c) => ({
                          name: humanizeLabel(c.category),
                          value: c.count,
                        }))}
                        dataKey="value"
                        nameKey="name"
                        cx="50%"
                        cy="50%"
                        innerRadius={45}
                        outerRadius={78}
                        paddingAngle={3}
                      >
                        {data.category_breakdown.map((_, idx) => (
                          <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
            </section>
          </div>

          {/* Employee Activity Table */}
          <section className="overflow-hidden rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8]">
            <div className="border-b border-[rgba(26,23,20,0.15)] px-5 py-4">
              <h2 className="text-base font-bold text-[#1a1714]">Employee Activity</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-[#f7f3ec] text-xs font-semibold text-[#5a5148] uppercase border-b border-[rgba(26,23,20,0.15)]">
                  <tr>
                    <th className="px-5 py-3">Executive</th>
                    <th className="px-5 py-3">Team</th>
                    <th className="px-5 py-3 text-right">Visits</th>
                    <th className="px-5 py-3 text-right">Confirmed</th>
                    <th className="px-5 py-3 text-right">Open Commitments</th>
                    <th className="px-5 py-3 text-right">Overdue</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[rgba(26,23,20,0.09)]">
                  {data.employee_activity.map((row) => (
                    <tr key={row.employee_id} className="hover:bg-[#f7f3ec]">
                      <td className="px-5 py-3">
                        <p className="font-semibold text-[#1a1714]">{row.employee_name}</p>
                        <p className="text-xs text-[#5a5148]">{row.email}</p>
                      </td>
                      <td className="px-5 py-3 text-xs text-[#5a5148]">{row.team_name || '—'}</td>
                      <td className="px-5 py-3 text-right font-semibold">{row.total_visits}</td>
                      <td className="px-5 py-3 text-right text-[#427b58] font-semibold">
                        {row.confirmed_reports}
                      </td>
                      <td className="px-5 py-3 text-right text-[#8a5d00] font-medium">
                        {row.pending_commitments}
                      </td>
                      <td className="px-5 py-3 text-right">
                        {row.overdue_items > 0 ? (
                          <span className="rounded-full bg-[#fdf0ee] border border-[#cc241d]/30 px-2 py-0.5 text-xs font-bold text-[#cc241d]">
                            {row.overdue_items}
                          </span>
                        ) : (
                          <span className="text-[#5a5148]/75">0</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Opportunities & Complaints */}
          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-5 space-y-3">
              <h2 className="flex items-center gap-2 text-base font-bold text-[#1a1714]">
                <Lightbulb className="h-4 w-4 text-[#d95314]" /> Sales Opportunities
              </h2>
              {data.opportunities.length === 0 ? (
                <p className="text-sm text-[#5a5148]/75">No opportunities captured yet.</p>
              ) : (
                <div className="space-y-2.5">
                  {data.opportunities.map((o, idx) => (
                    <Link
                      key={idx}
                      to={`/visits/${o.visit_id}`}
                      className="block rounded-[12px] border border-[rgba(26,23,20,0.12)] bg-[#f7f3ec] p-3 hover:bg-[#ff7a3a]/12"
                    >
                      <p className="text-sm font-medium text-[#1a1714]">{o.text}</p>
                      <p className="mt-1 text-xs text-[#5a5148]">
                        {o.customer_name} · {o.executive_name} · {formatDate(o.visit_date)}
                      </p>
                    </Link>
                  ))}
                </div>
              )}
            </section>

            <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-5 space-y-3">
              <h2 className="flex items-center gap-2 text-base font-bold text-[#7f1a16]">
                <AlertTriangle className="h-4 w-4 text-[#cc241d]" /> Complaints & Pending Payments
              </h2>
              {data.complaints.length === 0 ? (
                <p className="text-sm text-[#5a5148]/75">No complaints or warnings flagged.</p>
              ) : (
                <div className="space-y-2.5">
                  {data.complaints.map((c, idx) => (
                    <Link
                      key={idx}
                      to={`/visits/${c.visit_id}`}
                      className="block rounded-[12px] border border-[#cc241d]/20 bg-[#fdf0ee] p-3 hover:bg-[#fdf0ee]"
                    >
                      <p className="text-sm font-medium text-[#1a1714]">{c.text}</p>
                      <p className="mt-1 text-xs text-[#5a5148]">
                        {c.customer_name} · {c.executive_name} · {formatDate(c.visit_date)}
                      </p>
                    </Link>
                  ))}
                </div>
              )}
            </section>
          </div>

          <EffortAndExportPanel />
        </>
      ) : null}
    </div>
  )
}
