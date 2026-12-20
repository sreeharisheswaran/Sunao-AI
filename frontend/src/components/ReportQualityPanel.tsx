import { useState } from 'react'
import { AlertCircle, CheckCircle2, HelpCircle, ShieldCheck } from 'lucide-react'
import { apiRequest } from '../lib/api'
import type { ReportQualityCheck, VisitDetail, VisitReportSchema } from '../types'
import { ErrorBanner } from './ErrorBanner'

export function ReportQualityPanel({
  visitId,
  quality,
  reportDraft,
  onUpdated,
}: {
  visitId: string
  quality: ReportQualityCheck | null | undefined
  reportDraft: VisitReportSchema
  onUpdated: (updated: VisitDetail) => void
}) {
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (!quality) return null

  const unanswered = quality.clarification_questions.filter((q) => !q.answered)
  const statusTone =
    quality.status === 'ready'
      ? 'bg-[#689d6a]/15 text-[#427b58] border-[#689d6a]/35'
      : quality.status === 'needs_clarification'
        ? 'bg-[#d79921]/18 text-[#8a5d00] border-[#d79921]/40'
        : 'bg-[#cc241d]/12 text-[#a31d17] border-[#cc241d]/30'

  const statusLabel =
    quality.status === 'ready'
      ? 'Ready to Confirm'
      : quality.status === 'needs_clarification'
        ? 'Needs Clarification'
        : 'Incomplete'

  const handleApplyAnswers = async () => {
    const cleaned = Object.fromEntries(
      Object.entries(answers).filter(([, v]) => v && v.trim().length > 0)
    )
    if (Object.keys(cleaned).length === 0) return
    setError(null)
    setSaving(true)
    try {
      const updated = await apiRequest<VisitDetail>(`/visits/${visitId}/clarifications`, {
        method: 'POST',
        body: { answers: cleaned, structured_json: reportDraft },
      })
      setAnswers({})
      onUpdated(updated)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save clarification answers.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="sunao-card p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-[12px] bg-[#1a1714] font-mono text-base font-bold text-[#ff7a3a]">
            {quality.score}
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-display text-lg font-semibold text-[#1a1714]">
                AI Report Quality Check
              </h2>
              <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-medium ${statusTone}`}>
                {statusLabel}
              </span>
            </div>
            <p className="text-xs text-[#5a5148]">
              {quality.score >= 82
                ? 'All critical visit fields are captured and validated.'
                : `${unanswered.length} clarification item(s) flagged before finalizing.`}
            </p>
          </div>
        </div>
        <div className="h-2.5 w-36 overflow-hidden rounded-full bg-[#e1d9cb]">
          <div
            className="h-full transition-all duration-300"
            style={{
              width: `${quality.score}%`,
              backgroundColor:
                quality.score >= 82 ? '#427b58' : quality.score >= 55 ? '#d79921' : '#cc241d',
            }}
          />
        </div>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}

      {/* Validation Checklist */}
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {quality.checks.map((chk) => (
          <div
            key={chk.key}
            className={`flex items-start gap-2 rounded-[10px] border px-3 py-2 text-xs ${
              chk.passed
                ? 'border-[#689d6a]/25 bg-[#689d6a]/8 text-[#2e2a27]'
                : chk.severity === 'critical'
                  ? 'border-[#cc241d]/30 bg-[#fdf0ee] text-[#7f1a16]'
                  : 'border-[#d79921]/35 bg-[#fbf3df] text-[#1a1714]'
            }`}
          >
            {chk.passed ? (
              <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#427b58]" />
            ) : (
              <AlertCircle
                className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${
                  chk.severity === 'critical' ? 'text-[#cc241d]' : 'text-[#b57614]'
                }`}
              />
            )}
            <div>
              <p className="font-semibold">{chk.label}</p>
              <p className="opacity-85 mt-0.5">{chk.message}</p>
            </div>
          </div>
        ))}
      </div>

      {/* Interactive Clarification Questions (only when needed!) */}
      {unanswered.length > 0 && (
        <div className="rounded-[12px] border border-[#d95314]/30 bg-[#fff4e6] p-4 space-y-3">
          <p className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-[#b5410e]">
            <HelpCircle className="h-4 w-4" /> Clarifications Requested ({unanswered.length})
          </p>
          <div className="space-y-3">
            {unanswered.map((q) => (
              <div key={q.id} className="rounded-[10px] border border-[rgba(26,23,20,0.12)] bg-[#fffdf8] p-3 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-[#1a1714]">{q.question}</span>
                  <span className="font-mono text-[11px] text-[#5a5148]">“{q.phrase}”</span>
                </div>
                <p className="text-[11px] text-[#5a5148]">{q.reason}</p>
                <input
                  type="text"
                  value={answers[q.id] || ''}
                  onChange={(e) => setAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))}
                  placeholder="Type clarification (e.g., 2026-12-26, Rs. 15,000, or 50 cartons)"
                  className="w-full rounded-[10px] border border-[rgba(26,23,20,0.2)] bg-[#f7f3ec]/60 px-3 py-1.5 text-xs focus:border-[#d95314] focus:bg-[#fffdf8] focus:outline-none"
                />
              </div>
            ))}
          </div>
          <div className="flex justify-end">
            <button
              type="button"
              disabled={saving || !Object.values(answers).some((v) => v.trim())}
              onClick={() => void handleApplyAnswers()}
              className="sunao-btn-dark !py-2 !px-4 !text-xs"
            >
              <ShieldCheck className="h-3.5 w-3.5 text-[#ff7a3a]" />
              {saving ? 'Applying...' : 'Apply Answers & Re-check'}
            </button>
          </div>
        </div>
      )}
    </section>
  )
}
