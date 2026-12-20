import { useEffect, useState } from 'react'
import { Info } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { apiRequest } from '../lib/api'
import { todayIsoDate } from '../lib/format'
import { ErrorBanner } from '../components/ErrorBanner'
import { LoadingState } from '../components/LoadingState'

interface EmployeePerfRow {
  employee_id: string
  employee_name: string
  email: string
  role: string
  team_name: string
  total_visits: number
  completed_visits: number
  unique_customers_engaged: number
  confirmed_orders: number
  reporting_consistency_pct: number
  follow_up_completion_pct: number
  on_time_commitment_pct: number
  pending_commitments: number
  overdue_actions: number
  reliability_score: number
}

interface EmployeePerfResponse {
  date_from: string
  date_to: string
  scoring_formula: string
  employees: EmployeePerfRow[]
}

function shiftDate(daysDelta: number): string {
  const d = new Date()
  d.setDate(d.getDate() + daysDelta)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export function EmployeePerformancePage() {
  const [dateFrom, setDateFrom] = useState(shiftDate(-29))
  const [dateTo, setDateTo] = useState(todayIsoDate())
  const [employeeFilter, setEmployeeFilter] = useState('')
  const [data, setData] = useState<EmployeePerfResponse | null>(null)
  const [allEmployees, setAllEmployees] = useState<EmployeePerfRow[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    setError(null)
    const params = new URLSearchParams({ date_from: dateFrom, date_to: dateTo })
    if (employeeFilter) params.set('employee_id', employeeFilter)
    apiRequest<EmployeePerfResponse>(`/analytics/employees?${params.toString()}`)
      .then((res) => {
        setData(res)
        if (!employeeFilter) setAllEmployees(res.employees)
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Unable to load performance data.'))
      .finally(() => setLoading(false))
  }, [dateFrom, dateTo, employeeFilter])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="sunao-kicker">Transparent Metrics</p>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-[#1a1714]">
            Employee Performance Analytics
          </h1>
          <p className="text-sm text-[#5a5148]">
            Measures reliability, reporting consistency, and commitment follow-through — not just visit counts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={employeeFilter}
            onChange={(e) => setEmployeeFilter(e.target.value)}
            className="rounded-[10px] border border-[rgba(26,23,20,0.2)] bg-[#fffdf8] px-3 py-1.5 text-xs font-medium"
          >
            <option value="">All employees</option>
            {allEmployees.map((e) => (
              <option key={e.employee_id} value={e.employee_id}>
                {e.employee_name}
              </option>
            ))}
          </select>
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
        <LoadingState label="Computing employee metrics..." />
      ) : data ? (
        <>
          {/* Transparent Scoring Formula Notice */}
          <div className="flex items-start gap-2.5 rounded-[12px] border border-[#d95314]/25 bg-[#fff4e6] px-4 py-3 text-xs text-[#2e2a27]">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#d95314]" />
            <span>
              <strong className="text-[#b5410e]">How scores are calculated:</strong>{' '}
              {data.scoring_formula}
            </span>
          </div>

          {/* Comparison Chart */}
          {data.employees.length > 0 && (
            <section className="sunao-card p-5 space-y-3">
              <h2 className="text-sm font-bold text-[#1a1714]">Quality & Execution Comparison (%)</h2>
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={data.employees.map((e) => ({
                      name: e.employee_name.split(' ')[0],
                      Consistency: e.reporting_consistency_pct,
                      'Follow-up Rate': e.follow_up_completion_pct,
                      'On-Time Commits': e.on_time_commitment_pct,
                    }))}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e3dbcd" />
                    <XAxis dataKey="name" tick={{ fontSize: 12, fill: '#5a5148' }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#5a5148' }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#fffdf8',
                        borderColor: 'rgba(26,23,20,0.18)',
                        borderRadius: '10px',
                        fontSize: '12px',
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="Consistency" fill="#1a1714" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Follow-up Rate" fill="#ff7a3a" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="On-Time Commits" fill="#427b58" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          )}

          {/* Metrics Table */}
          <section className="sunao-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-[rgba(26,23,20,0.12)] bg-[#f7f3ec] text-[11px] font-semibold uppercase tracking-wide text-[#5a5148]">
                  <tr>
                    <th className="px-4 py-3">Employee</th>
                    <th className="px-4 py-3 text-right">Visits</th>
                    <th className="px-4 py-3 text-right">Customers</th>
                    <th className="px-4 py-3 text-right">Orders</th>
                    <th className="px-4 py-3 text-right">Consistency</th>
                    <th className="px-4 py-3 text-right">Follow-ups</th>
                    <th className="px-4 py-3 text-right">On-Time</th>
                    <th className="px-4 py-3 text-right">Overdue</th>
                    <th className="px-4 py-3 text-right">Score</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[rgba(26,23,20,0.09)]">
                  {data.employees.map((e) => (
                    <tr key={e.employee_id} className="hover:bg-[#f7f3ec]/60">
                      <td className="px-4 py-3">
                        <p className="font-semibold text-[#1a1714]">{e.employee_name}</p>
                        <p className="text-[11px] text-[#5a5148]">{e.team_name}</p>
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs">
                        {e.completed_visits}/{e.total_visits}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs">
                        {e.unique_customers_engaged}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs text-[#427b58] font-semibold">
                        {e.confirmed_orders}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs">
                        {e.reporting_consistency_pct}%
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs">
                        {e.follow_up_completion_pct}%
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs">
                        {e.on_time_commitment_pct}%
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs">
                        {e.overdue_actions > 0 ? (
                          <span className="rounded-full bg-[#cc241d]/12 px-2 py-0.5 font-semibold text-[#cc241d]">
                            {e.overdue_actions}
                          </span>
                        ) : (
                          '0'
                        )}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <span className="inline-flex rounded-full bg-[#1a1714] px-2.5 py-0.5 font-mono text-xs font-bold text-[#ff7a3a]">
                          {e.reliability_score}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : null}
    </div>
  )
}
