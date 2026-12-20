import { useCallback, useEffect, useState } from 'react'
import { Clock, Download, Save } from 'lucide-react'
import { apiRequest, getAccessToken } from '../lib/api'
import { ErrorBanner } from './ErrorBanner'

interface EffortMetrics {
  confirmed_reports_count: number
  measurement_kind?: string
  long_duration_reports_included?: boolean
  sample_sizes: {
    voice_duration: number
    ai_processing: number
    employee_review: number
    active_employee_effort?: number
    total_elapsed: number
  }
  metric_accuracy?: {
    voice_duration: string
    employee_review: string
  }
  avg_voice_duration_seconds: number | null
  avg_ai_processing_seconds: number | null
  avg_employee_review_seconds: number | null
  avg_active_employee_minutes?: number | null
  median_active_employee_minutes?: number | null
  avg_total_sunao_minutes: number | null
  median_total_sunao_minutes?: number | null
  reports_with_user_edits: number
  manual_baseline_minutes: number | null
  manual_baseline_notes: string
  time_saved_minutes_per_report: number | null
  percentage_time_saved: number | null
  note: string
}

export function EffortAndExportPanel() {
  const [metrics, setMetrics] = useState<EffortMetrics | null>(null)
  const [baselineInput, setBaselineInput] = useState('')
  const [baselineNote, setBaselineNote] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [exporting, setExporting] = useState<'csv' | 'json' | null>(null)

  const load = useCallback(async () => {
    try {
      const m = await apiRequest<EffortMetrics>('/analytics/effort-metrics')
      setMetrics(m)
      setBaselineInput(m.manual_baseline_minutes ? String(m.manual_baseline_minutes) : '')
      setBaselineNote(m.manual_baseline_notes || '')
    } catch {
      // Optional panel
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const handleSaveBaseline = async () => {
    const val = Number(baselineInput)
    if (!Number.isFinite(val) || val <= 0) {
      setError('Enter a positive measured manual reporting time in minutes.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      await apiRequest('/analytics/effort-baseline', {
        method: 'PUT',
        body: { manual_baseline_minutes: val, baseline_notes: baselineNote },
      })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save manual baseline.')
    } finally {
      setSaving(false)
    }
  }

  const handleExport = async (fmt: 'csv' | 'json') => {
    setExporting(fmt)
    setError(null)
    try {
      const tok = getAccessToken()
      const res = await fetch(`/api/v1/exports/visits?format=${fmt}&confirmed_only=true`, {
        headers: tok ? { Authorization: `Bearer ${tok}` } : {},
      })
      if (!res.ok) throw new Error(`Export failed (${res.status})`)
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `sunao_visits_export.${fmt}`
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed.')
    } finally {
      setExporting(null)
    }
  }

  return (
    <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-5 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-2">
          <Clock className="h-4 w-4 text-[#d95314]" />
          <div>
            <h2 className="text-base font-bold text-[#1a1714]">
              Reporting Effort Reduction &amp; CRM-Ready Exports
            </h2>
            <p className="text-xs text-[#5a5148]">
              Real measured durations from confirmed reports. No fabricated baselines or auto-CRM claims.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={exporting !== null}
            onClick={() => void handleExport('csv')}
            className="inline-flex items-center gap-1.5 rounded-[10px] border border-[rgba(26,23,20,0.2)] bg-[#fffdf8] px-3 py-1.5 text-xs font-semibold text-[#1a1714] hover:bg-[#f7f3ec] disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" /> {exporting === 'csv' ? 'Exporting...' : 'Export CSV'}
          </button>
          <button
            type="button"
            disabled={exporting !== null}
            onClick={() => void handleExport('json')}
            className="inline-flex items-center gap-1.5 rounded-[10px] border border-[rgba(26,23,20,0.2)] bg-[#fffdf8] px-3 py-1.5 text-xs font-semibold text-[#1a1714] hover:bg-[#f7f3ec] disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" /> {exporting === 'json' ? 'Exporting...' : 'Export JSON'}
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}

      {metrics && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-[10px] bg-[#f7f3ec] p-3">
              <p className="text-[11px] font-semibold uppercase text-[#5a5148]">Avg Voice Note</p>
              <p className="mt-1 font-mono text-lg font-bold text-[#1a1714]">
                {metrics.avg_voice_duration_seconds != null
                  ? `${metrics.avg_voice_duration_seconds}s`
                  : '—'}
              </p>
              <p className="text-[11px] text-[#5a5148]">
                n = {metrics.sample_sizes.voice_duration}
                {metrics.metric_accuracy?.voice_duration
                  ? ` · ${metrics.metric_accuracy.voice_duration}`
                  : ''}
              </p>
            </div>
            <div className="rounded-[10px] bg-[#f7f3ec] p-3">
              <p className="text-[11px] font-semibold uppercase text-[#5a5148]">Avg AI Processing</p>
              <p className="mt-1 font-mono text-lg font-bold text-[#1a1714]">
                {metrics.avg_ai_processing_seconds != null
                  ? `${metrics.avg_ai_processing_seconds}s`
                  : '—'}
              </p>
              <p className="text-[11px] text-[#5a5148]">n = {metrics.sample_sizes.ai_processing}</p>
            </div>
            <div className="rounded-[10px] bg-[#f7f3ec] p-3">
              <p className="text-[11px] font-semibold uppercase text-[#5a5148]">Active Effort (Rec + Review)</p>
              <p className="mt-1 font-mono text-lg font-bold text-[#1a1714]">
                {metrics.avg_active_employee_minutes != null
                  ? `${metrics.avg_active_employee_minutes} min`
                  : metrics.avg_total_sunao_minutes != null
                    ? `${metrics.avg_total_sunao_minutes} min`
                    : '—'}
              </p>
              <p className="text-[11px] text-[#5a5148]">
                {metrics.median_active_employee_minutes != null
                  ? `med ${metrics.median_active_employee_minutes}m · total ${metrics.avg_total_sunao_minutes ?? '—'}m`
                  : `n = ${metrics.sample_sizes.total_elapsed} confirmed`}
                {metrics.metric_accuracy?.employee_review === 'approximate'
                  ? ' (approx)'
                  : ''}
              </p>
            </div>
            <div className="rounded-[10px] border border-[#427b58]/30 bg-[#689d6a]/12 p-3">
              <p className="text-[11px] font-semibold uppercase text-[#2d573d]">Time Saved</p>
              <p className="mt-1 font-mono text-lg font-bold text-[#2d573d]">
                {metrics.time_saved_minutes_per_report != null
                  ? `${metrics.time_saved_minutes_per_report} min (${metrics.percentage_time_saved}%)`
                  : 'Set baseline'}
              </p>
              <p className="text-[11px] text-[#2d573d]/80">
                {metrics.manual_baseline_minutes != null
                  ? `vs ${metrics.manual_baseline_minutes} min manual`
                  : 'Baseline required'}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-end gap-2 rounded-[10px] border border-[rgba(26,23,20,0.12)] bg-[#f7f3ec]/60 p-3">
            <div className="w-40">
              <label className="text-[11px] font-semibold text-[#5a5148]">
                Measured Manual Baseline (min)
              </label>
              <input
                type="number"
                step="0.5"
                min="0.5"
                value={baselineInput}
                onChange={(e) => setBaselineInput(e.target.value)}
                placeholder="e.g. 12"
                className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.2)] bg-white px-2.5 py-1.5 text-xs"
              />
            </div>
            <div className="flex-1 min-w-[180px]">
              <label className="text-[11px] font-semibold text-[#5a5148]">
                Measurement Note (how baseline was timed)
              </label>
              <input
                type="text"
                value={baselineNote}
                onChange={(e) => setBaselineNote(e.target.value)}
                placeholder="e.g. Timed 5 manual Excel/WhatsApp reports"
                className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.2)] bg-white px-2.5 py-1.5 text-xs"
              />
            </div>
            <button
              type="button"
              disabled={saving}
              onClick={() => void handleSaveBaseline()}
              className="inline-flex items-center gap-1 rounded-lg bg-[#1a1714] px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" /> {saving ? 'Saving...' : 'Save Baseline'}
            </button>
          </div>
          <p className="text-[11px] text-[#5a5148]">{metrics.note}</p>
        </>
      )}
    </section>
  )
}
