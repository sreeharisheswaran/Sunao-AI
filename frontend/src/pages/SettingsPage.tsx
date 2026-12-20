import { useEffect, useState } from 'react'
import { CheckCircle2, Plus, Shield, Sparkles, Users } from 'lucide-react'
import { apiRequest } from '../lib/api'
import { useAuth } from '../lib/auth'
import { humanizeLabel } from '../lib/format'
import type { Organization, Team, UserSummary } from '../types'
import { ErrorBanner } from '../components/ErrorBanner'
import { StatusBadge } from '../components/StatusBadge'

export function SettingsPage() {
  const { user, aiStatus, refreshAIStatus } = useAuth()
  const isAdmin = user?.role === 'admin'
  const isManagerOrAdmin = user?.role === 'admin' || user?.role === 'manager'

  const [org, setOrg] = useState<Organization | null>(null)
  const [teams, setTeams] = useState<Team[]>([])
  const [users, setUsers] = useState<UserSummary[]>([])
  const [newUser, setNewUser] = useState({
    full_name: '',
    email: '',
    password: '',
    role: 'field_executive',
    preferred_language: 'hinglish',
  })
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = async () => {
    try {
      const [o, t] = await Promise.all([
        apiRequest<Organization>('/org'),
        apiRequest<Team[]>('/org/teams'),
      ])
      setOrg(o)
      setTeams(t)
      if (isManagerOrAdmin) {
        const u = await apiRequest<UserSummary[]>('/org/users')
        setUsers(u)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load settings.')
    }
  }

  useEffect(() => {
    void load()
    void refreshAIStatus()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const saveRetention = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!org) return
    setError(null)
    try {
      const updated = await apiRequest<Organization>('/org', {
        method: 'PATCH',
        body: {
          name: org.name,
          audio_retention_days: org.audio_retention_days,
          transcript_retention_days: org.transcript_retention_days,
        },
      })
      setOrg(updated)
      setMessage('Organization retention policy updated.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save settings.')
    }
  }

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      await apiRequest('/org/users', { method: 'POST', body: newUser })
      setNewUser({
        full_name: '',
        email: '',
        password: '',
        role: 'field_executive',
        preferred_language: 'hinglish',
      })
      setMessage('Team member added successfully.')
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create user.')
    }
  }

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-display font-semibold text-[#1a1714]">Settings & Integrations</h1>
        <p className="text-sm text-[#5a5148]">AI configuration status, data retention, and team role management.</p>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}
      {message && (
        <div className="flex items-center gap-2 rounded-[12px] border border-[#689d6a]/35 bg-[#689d6a]/12 px-4 py-3 text-sm text-[#2d573d]">
          <CheckCircle2 className="h-4 w-4 text-[#427b58]" /> {message}
        </div>
      )}

      {/* AI Configuration Status */}
      <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-base font-bold text-[#1a1714]">
            <Sparkles className="h-4 w-4 text-[#d95314]" /> AI & Speech Integration Status
          </h2>
          <StatusBadge
            value={aiStatus?.ai_configured ? 'completed' : aiStatus?.stt_configured ? 'in_progress' : 'overdue'}
            label={
              aiStatus?.ai_configured
                ? 'STT + LLM Ready'
                : aiStatus?.stt_configured
                  ? 'STT Ready (LLM Needed)'
                  : 'API Keys Missing'
            }
          />
        </div>
        <p className="text-sm text-[#5a5148]">{aiStatus?.message}</p>
        {aiStatus && (
          <div className="grid gap-3 pt-2 sm:grid-cols-3 text-xs">
            <div className="rounded-[12px] bg-[#f7f3ec] p-3">
              <p className="text-[#5a5148]">Speech-to-Text ({aiStatus.stt_provider})</p>
              <p className="mt-1 font-mono font-semibold text-[#1a1714]">
                {aiStatus.stt_configured ? aiStatus.transcription_model : 'Not configured'}
              </p>
            </div>
            <div className="rounded-[12px] bg-[#f7f3ec] p-3">
              <p className="text-[#5a5148]">Report LLM ({aiStatus.llm_provider})</p>
              <p className="mt-1 font-mono font-semibold text-[#1a1714]">
                {aiStatus.llm_configured ? aiStatus.report_model : 'Not configured'}
              </p>
            </div>
            <div className="rounded-[12px] bg-[#f7f3ec] p-3">
              <p className="text-[#5a5148]">Audio Limits</p>
              <p className="mt-1 font-semibold text-[#1a1714]">
                {aiStatus.max_audio_file_mb} MB / {Math.round(aiStatus.max_audio_duration_seconds / 60)} min
              </p>
            </div>
          </div>
        )}
      </section>

      {/* Data Retention Policy */}
      {org && (
        <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-5 space-y-4">
          <h2 className="flex items-center gap-2 text-base font-bold text-[#1a1714]">
            <Shield className="h-4 w-4 text-[#1a1714]" /> Organization & Data Retention
          </h2>
          <form onSubmit={saveRetention} className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="text-xs font-medium text-[#5a5148]">Organization Name</label>
              <input
                type="text"
                disabled={!isAdmin}
                value={org.name}
                onChange={(e) => setOrg({ ...org, name: e.target.value })}
                className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm disabled:bg-[#f7f3ec]"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[#5a5148]">Audio Retention (Days)</label>
              <input
                type="number"
                min={1}
                max={3650}
                disabled={!isAdmin}
                value={org.audio_retention_days}
                onChange={(e) =>
                  setOrg({ ...org, audio_retention_days: Number(e.target.value) })
                }
                className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm disabled:bg-[#f7f3ec]"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[#5a5148]">Transcript Retention (Days)</label>
              <input
                type="number"
                min={1}
                max={3650}
                disabled={!isAdmin}
                value={org.transcript_retention_days}
                onChange={(e) =>
                  setOrg({ ...org, transcript_retention_days: Number(e.target.value) })
                }
                className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm disabled:bg-[#f7f3ec]"
              />
            </div>
            {isAdmin && (
              <div className="sm:col-span-3 flex justify-end">
                <button
                  type="submit"
                  className="rounded-[12px] bg-[#1a1714] px-4 py-2 text-sm font-semibold text-white hover:bg-[#1a1714]"
                >
                  Save Policy
                </button>
              </div>
            )}
          </form>
        </section>
      )}

      {/* Teams & RBAC Users */}
      {isManagerOrAdmin && (
        <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-5 space-y-4">
          <h2 className="flex items-center gap-2 text-base font-bold text-[#1a1714]">
            <Users className="h-4 w-4 text-[#1a1714]" /> Team Members ({users.length}) · Teams ({teams.length})
          </h2>

          <div className="divide-y divide-[rgba(26,23,20,0.09)] rounded-[12px] border border-[rgba(26,23,20,0.15)]">
            {users.map((u) => (
              <div key={u.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
                <div>
                  <p className="font-semibold text-[#1a1714]">{u.full_name}</p>
                  <p className="text-xs text-[#5a5148]">{u.email}</p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge value="inferred" label={humanizeLabel(u.role)} />
                  <StatusBadge value={u.is_active ? 'completed' : 'cancelled'} label={u.is_active ? 'Active' : 'Inactive'} />
                </div>
              </div>
            ))}
          </div>

          {isAdmin && (
            <form onSubmit={createUser} className="grid gap-3 rounded-[12px] bg-[#f7f3ec] p-4 sm:grid-cols-5">
              <input
                type="text"
                required
                placeholder="Full Name"
                value={newUser.full_name}
                onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })}
                className="rounded-lg border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3 py-2 text-xs"
              />
              <input
                type="email"
                required
                placeholder="Email"
                value={newUser.email}
                onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
                className="rounded-lg border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3 py-2 text-xs"
              />
              <input
                type="password"
                required
                minLength={8}
                placeholder="Temp Password"
                value={newUser.password}
                onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
                className="rounded-lg border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3 py-2 text-xs"
              />
              <select
                value={newUser.role}
                onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}
                className="rounded-lg border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3 py-2 text-xs"
              >
                <option value="field_executive">Field Executive</option>
                <option value="manager">Manager</option>
                <option value="admin">Admin</option>
              </select>
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-1 rounded-lg bg-[#1a1714] px-3 py-2 text-xs font-semibold text-white hover:bg-[#1a1714]"
              >
                <Plus className="h-3.5 w-3.5" /> Add User
              </button>
            </form>
          )}
        </section>
      )}
    </div>
  )
}
