import { useEffect, useState } from 'react'
import { apiRequest } from '../lib/api'
import { formatDateTime, humanizeLabel } from '../lib/format'
import type { AuditLogItem } from '../types'
import { ErrorBanner } from '../components/ErrorBanner'
import { LoadingState } from '../components/LoadingState'
import { StatusBadge } from '../components/StatusBadge'

export function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogItem[]>([])
  const [entityFilter, setEntityFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    const qs = entityFilter ? `?entity_type=${entityFilter}` : ''
    apiRequest<AuditLogItem[]>(`/audit-logs${qs}`)
      .then(setLogs)
      .catch((err) => setError(err instanceof Error ? err.message : 'Unable to load audit trail.'))
      .finally(() => setLoading(false))
  }, [entityFilter])

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-display font-semibold text-[#1a1714]">Audit Trail</h1>
          <p className="text-sm text-[#5a5148]">
            Immutable record of transcripts, AI generations, manual edits, confirmations, and approvals.
          </p>
        </div>
        <select
          value={entityFilter}
          onChange={(e) => setEntityFilter(e.target.value)}
          className="rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-2 text-sm"
        >
          <option value="">All event types</option>
          <option value="visit">Visits</option>
          <option value="transcription">Transcriptions</option>
          <option value="ai_report">AI Reports</option>
          <option value="follow_up_message">Follow-up Messages</option>
          <option value="customer">Customers</option>
          <option value="action_item">Action Items</option>
          <option value="commitment">Commitments</option>
        </select>
      </div>

      {error && <ErrorBanner message={error} />}
      {loading ? (
        <LoadingState />
      ) : (
        <div className="overflow-hidden rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8]">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#f7f3ec] text-xs font-semibold text-[#5a5148] uppercase border-b border-[rgba(26,23,20,0.15)]">
                <tr>
                  <th className="px-4 py-3">Timestamp</th>
                  <th className="px-4 py-3">Actor</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[rgba(26,23,20,0.09)]">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-[#f7f3ec]">
                    <td className="px-4 py-3 whitespace-nowrap text-xs text-[#5a5148]">
                      {formatDateTime(log.created_at)}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-xs font-semibold text-[#1a1714]">
                      {log.actor_name || 'System'}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <StatusBadge value="inferred" label={humanizeLabel(log.action)} />
                    </td>
                    <td className="px-4 py-3 text-xs text-[#2e2a27]">{log.summary}</td>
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
