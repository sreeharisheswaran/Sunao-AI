import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bell, CheckCheck } from 'lucide-react'
import { apiRequest } from '../lib/api'
import { formatDateTime } from '../lib/format'
import type { NotificationItem } from '../types'
import { ErrorBanner } from '../components/ErrorBanner'
import { LoadingState } from '../components/LoadingState'

export function NotificationsPage() {
  const [items, setItems] = useState<NotificationItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    apiRequest<NotificationItem[]>('/notifications')
      .then(setItems)
      .catch((err) => setError(err instanceof Error ? err.message : 'Could not load notifications.'))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
  }, [])

  const markRead = async (id: string) => {
    await apiRequest(`/notifications/${id}/read`, { method: 'POST' })
    load()
  }

  const markAllRead = async () => {
    await apiRequest('/notifications/read-all', { method: 'POST' })
    load()
  }

  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-display font-semibold text-[#1a1714]">Notifications</h1>
          <p className="text-sm text-[#5a5148]">Alerts for completed reports, urgent complaints, and overdue promises.</p>
        </div>
        {items.some((i) => !i.is_read) && (
          <button
            type="button"
            onClick={() => void markAllRead()}
            className="inline-flex items-center gap-1.5 rounded-[12px] border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3.5 py-2 text-xs font-semibold text-[#2e2a27] hover:bg-[#f7f3ec]"
          >
            <CheckCheck className="h-4 w-4" /> Mark all read
          </button>
        )}
      </div>

      {error && <ErrorBanner message={error} />}
      {loading ? (
        <LoadingState />
      ) : items.length === 0 ? (
        <div className="rounded-[14px] border border-dashed border-[rgba(26,23,20,0.22)] bg-[#fffdf8] py-12 text-center text-sm text-[#5a5148]">
          <Bell className="mx-auto h-6 w-6 text-[#5a5148]/75 mb-2" />
          No notifications yet.
        </div>
      ) : (
        <div className="space-y-2.5">
          {items.map((n) => (
            <div
              key={n.id}
              className={`rounded-[14px] border p-4 transition ${
                n.is_read ? 'border-[rgba(26,23,20,0.15)] bg-[#fffdf8]' : 'border-[#d95314]/30 bg-[#ff7a3a]/10'
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-sm font-bold text-[#1a1714]">{n.title}</p>
                  <p className="mt-1 text-xs text-[#5a5148]">{n.message}</p>
                  <p className="mt-2 text-[11px] text-[#5a5148]/75">{formatDateTime(n.created_at)}</p>
                </div>
                <div className="flex flex-col items-end gap-2">
                  {n.visit_id && (
                    <Link
                      to={`/visits/${n.visit_id}`}
                      className="text-xs font-semibold text-[#d95314] hover:underline"
                    >
                      Open visit →
                    </Link>
                  )}
                  {!n.is_read && (
                    <button
                      type="button"
                      onClick={() => void markRead(n.id)}
                      className="text-xs font-medium text-[#5a5148] hover:text-[#1a1714]"
                    >
                      Mark read
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
