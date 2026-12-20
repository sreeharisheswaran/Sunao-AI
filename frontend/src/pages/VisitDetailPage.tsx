import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Loader2,
  RefreshCw,
  Save,
  Sparkles,
  Store,
  UserPlus,
} from 'lucide-react'
import { ApiError, apiRequest } from '../lib/api'
import { useAuth } from '../lib/auth'
import { formatDate, humanizeLabel } from '../lib/format'
import type { Customer, CustomerMatchResponse, VisitDetail, VisitReportSchema } from '../types'
import { AiStatusBanner } from '../components/AiStatusBanner'
import { AudioPlayer } from '../components/AudioPlayer'
import { ErrorBanner } from '../components/ErrorBanner'
import { FollowUpPanel } from '../components/FollowUpPanel'
import { LoadingState } from '../components/LoadingState'
import { PipelineStepper } from '../components/PipelineStepper'
import {
  ReconciliationPanel,
  type SelectedReconciliationDecision,
} from '../components/ReconciliationPanel'
import { ReportEditor } from '../components/ReportEditor'
import { ReportQualityPanel } from '../components/ReportQualityPanel'
import { StatusBadge } from '../components/StatusBadge'

function emptyReport(visit: VisitDetail): VisitReportSchema {
  return {
    schema_version: '2.0',
    visit_information: {
      employee_name: visit.executive_name,
      customer_name: visit.customer_name || 'Not provided',
      customer_type_hint: 'Not provided',
      visit_date: visit.visit_date,
      visit_time: visit.visit_time || 'Not provided',
      location: visit.location_text || 'Not provided',
      visit_category: visit.visit_category,
      visit_purpose: 'Not provided',
    },
    visit_summary: {
      summary: 'Not provided',
      main_discussion_points: [],
      customer_feedback: 'Not provided',
      business_observations: [],
    },
    customer_requirements: {
      products_or_services_requested: [],
      issues_or_complaints: [],
      special_requirements: [],
    },
    orders: [],
    payment_details: [],
    commitments_made: [],
    business_opportunities: {
      potential_orders: [],
      sales_opportunities: [],
      upselling_or_cross_selling: [],
    },
    action_items: [],
    follow_up: {
      next_follow_up_date_iso: null,
      next_follow_up_date_raw: 'Not provided',
      purpose: 'Not provided',
      suggested_channel: 'whatsapp',
    },
    important_warnings: {
      pending_payments: [],
      missed_commitments: [],
      unresolved_complaints: [],
      urgent_matters: [],
    },
    detected_languages: [],
    uncertain_or_unclear_items: [],
    missing_fields: [],
    source_fact_grounding: [],
  }
}

export function VisitDetailPage() {
  const { id } = useParams<{ id: string }>()
  const { aiStatus } = useAuth()

  const [visit, setVisit] = useState<VisitDetail | null>(null)
  const [reportDraft, setReportDraft] = useState<VisitReportSchema | null>(null)
  const [transcriptDraft, setTranscriptDraft] = useState('')
  const [manualTranscriptInput, setManualTranscriptInput] = useState('')
  const [showRawTranscript, setShowRawTranscript] = useState(false)

  const [customers, setCustomers] = useState<Customer[]>([])
  const [selectedCustomerId, setSelectedCustomerId] = useState('')
  const [matchResult, setMatchResult] = useState<CustomerMatchResponse | null>(null)
  const [createNewCustomer, setCreateNewCustomer] = useState(false)
  const [newCustomerName, setNewCustomerName] = useState('')
  const [newCustomerType, setNewCustomerType] = useState('retail_shop')
  const [newCustomerCity, setNewCustomerCity] = useState('')
  const [ignoreDupWarning, setIgnoreDupWarning] = useState(false)

  const [loading, setLoading] = useState(true)
  const [reviewStartedAt, setReviewStartedAt] = useState<string | null>(null)
  const [pendingReconciliations, setPendingReconciliations] = useState<SelectedReconciliationDecision[]>([])
  const [reconcileRefreshKey, setReconcileRefreshKey] = useState(0)
  const [saving, setSaving] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)

  const loadVisit = useCallback(async () => {
    if (!id) return
    try {
      const data = await apiRequest<VisitDetail>(`/visits/${id}`)
      setVisit(data)
      setSelectedCustomerId(data.customer_id || '')
      const latestReport = data.latest_report
      if (latestReport) {
        setReviewStartedAt((prev) => prev ?? new Date().toISOString())
        const rep = (latestReport.confirmed_json || latestReport.structured_json) as VisitReportSchema
        setReportDraft(rep)
        if (!data.customer_id && rep.visit_information.customer_name !== 'Not provided') {
          setNewCustomerName(rep.visit_information.customer_name)
          apiRequest<CustomerMatchResponse>(
            `/customers/match?q=${encodeURIComponent(rep.visit_information.customer_name)}`
          )
            .then(setMatchResult)
            .catch(() => {})
        }
      }
      if (data.transcriptions.length > 0) {
        setTranscriptDraft(data.transcriptions[0].effective_text)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load visit details.')
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    void loadVisit()
    apiRequest<Customer[]>('/customers').then(setCustomers).catch(() => {})
  }, [loadVisit])

  // Poll cleanly while background AI pipeline runs
  useEffect(() => {
    if (!visit || visit.status !== 'processing') return
    const handle = window.setInterval(() => {
      void loadVisit()
    }, 2500)
    return () => window.clearInterval(handle)
  }, [visit, loadVisit])

  const flashSuccess = (msg: string) => {
    setSuccess(msg)
    setTimeout(() => setSuccess(null), 4000)
  }

  const handleSaveTranscriptEdit = async () => {
    if (!visit || visit.transcriptions.length === 0) return
    setError(null)
    setSaving(true)
    try {
      const t = visit.transcriptions[0]
      await apiRequest(`/visits/${visit.id}/transcript/${t.id}`, {
        method: 'PATCH',
        body: { edited_text: transcriptDraft },
      })
      await loadVisit()
      flashSuccess('Transcript updated. Original raw transcript preserved for audit trail.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save transcript edit.')
    } finally {
      setSaving(false)
    }
  }

  const handleSubmitManualTranscript = async () => {
    if (!visit || !manualTranscriptInput.trim()) return
    setError(null)
    setSaving(true)
    try {
      await apiRequest(`/visits/${visit.id}/transcript`, {
        method: 'POST',
        body: {
          raw_text: manualTranscriptInput.trim(),
          run_ai_extraction: Boolean(aiStatus?.llm_configured),
        },
      })
      setManualTranscriptInput('')
      await loadVisit()
      flashSuccess('Transcript saved.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save transcript.')
    } finally {
      setSaving(false)
    }
  }

  const handleRetryAudioPipeline = async () => {
    if (!visit) return
    setError(null)
    try {
      await apiRequest(`/visits/${visit.id}/process`, { method: 'POST' })
      await loadVisit()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not start AI processing.')
    }
  }

  const handleReextract = async () => {
    if (!visit) return
    setError(null)
    setSaving(true)
    try {
      await apiRequest(`/visits/${visit.id}/extract-report`, { method: 'POST' })
      await loadVisit()
      flashSuccess('Structured report regenerated from latest transcript.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'AI extraction failed.')
    } finally {
      setSaving(false)
    }
  }

  const handleStartManualReport = async () => {
    if (!visit) return
    setError(null)
    setSaving(true)
    try {
      await apiRequest(`/visits/${visit.id}/manual-report`, {
        method: 'POST',
        body: { structured_json: emptyReport(visit) },
      })
      await loadVisit()
      flashSuccess('Created manual report draft (labeled clearly as manual entry).')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create manual draft.')
    } finally {
      setSaving(false)
    }
  }

  const handleSaveDraftReport = async () => {
    if (!visit || !reportDraft) return
    setError(null)
    setSaving(true)
    try {
      await apiRequest(`/visits/${visit.id}/report`, {
        method: 'PATCH',
        body: { structured_json: reportDraft },
      })
      await loadVisit()
      flashSuccess('Draft report changes saved.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save report draft.')
    } finally {
      setSaving(false)
    }
  }

  const handleConfirmReport = async () => {
    if (!visit || !reportDraft) return
    setError(null)
    setConfirming(true)
    try {
      await apiRequest(`/visits/${visit.id}/confirm`, {
        method: 'POST',
        body: {
          structured_json: reportDraft,
          customer_id: createNewCustomer ? null : selectedCustomerId || null,
          create_new_customer: createNewCustomer,
          new_customer_name: createNewCustomer ? newCustomerName : null,
          new_customer_type: newCustomerType,
          new_customer_city: newCustomerCity || null,
          ignore_duplicate_warning: ignoreDupWarning,
          review_started_at: reviewStartedAt,
          reconciliation_decisions: createNewCustomer ? [] : pendingReconciliations,
        },
      })
      setReconcileRefreshKey((k) => k + 1)
      await loadVisit()
      flashSuccess(
        'Visit confirmed atomically! Report, customer history, reconciliations, tasks, and audit trail updated.'
      )
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setReconcileRefreshKey((k) => k + 1)
        setError(
          `${err.message} Proposals have been refreshed — review and try confirming again.`
        )
      } else {
        setError(err instanceof Error ? err.message : 'Failed to confirm visit report.')
      }
    } finally {
      setConfirming(false)
    }
  }

  if (loading) return <LoadingState label="Loading visit workspace..." />
  if (!visit) return <ErrorBanner message={error || 'Visit not found.'} />

  const latestRec = visit.recordings[0]
  const latestTranscript = visit.transcriptions[0]

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link
            to="/visits"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#5a5148] hover:text-[#d95314]"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Visits
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-display font-semibold tracking-tight text-[#1a1714]">
              {visit.customer_name || 'Unassigned Visit'}
            </h1>
            <StatusBadge value={visit.status} />
          </div>
          <p className="mt-0.5 text-xs text-[#5a5148]">
            {formatDate(visit.visit_date)} {visit.visit_time ? `at ${visit.visit_time}` : ''} ·{' '}
            {humanizeLabel(visit.visit_category)} · Executive: {visit.executive_name}
          </p>
        </div>
      </div>

      {/* Pipeline Stepper */}
      <div className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4">
        <PipelineStepper
          visitStatus={visit.status}
          recordingStatus={latestRec?.processing_status}
        />
        {visit.status === 'processing' && (
          <p className="mt-3 flex items-center justify-center gap-2 text-xs font-medium text-[#d95314]">
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            Processing audio recording in background ({humanizeLabel(latestRec?.processing_status)})...
          </p>
        )}
      </div>

      <AiStatusBanner compact />
      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}
      {success && (
        <div className="flex items-center gap-2 rounded-[12px] border border-[#689d6a]/35 bg-[#689d6a]/12 px-4 py-3 text-sm font-medium text-[#2d573d]">
          <CheckCircle2 className="h-4 w-4 text-[#427b58]" /> {success}
        </div>
      )}

      {/* Duplicate Visit Warning */}
      {visit.possible_duplicate_of_id && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-[12px] border border-[#cc241d]/30 bg-[#fdf0ee] px-4 py-3 text-sm text-[#7f1a16]">
          <span className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-[#cc241d]" />
            Possible duplicate of another visit record.
          </span>
          <Link
            to={`/visits/${visit.possible_duplicate_of_id}`}
            className="text-xs font-bold underline"
          >
            Inspect existing visit
          </Link>
        </div>
      )}

      {/* Audio Recordings */}
      {visit.recordings.length > 0 && (
        <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-[#1a1714]">Audio Recording</h2>
            {latestRec && (
              <div className="flex items-center gap-2">
                <StatusBadge value={latestRec.processing_status} />
                {aiStatus?.stt_configured && latestRec.processing_status !== 'completed' && (
                  <button
                    type="button"
                    onClick={() => void handleRetryAudioPipeline()}
                    className="inline-flex items-center gap-1 rounded-lg bg-[#1a1714] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#2b2621]"
                  >
                    <RefreshCw className="h-3.5 w-3.5" /> {aiStatus.llm_configured ? 'Process with AI' : 'Transcribe Audio'}
                  </button>
                )}
              </div>
            )}
          </div>
          {latestRec?.processing_error && !visit.latest_report && (
            <ErrorBanner message={latestRec.processing_error} />
          )}
          {visit.recordings.map((rec) => (
            <AudioPlayer key={rec.id} visitId={visit.id} recording={rec} />
          ))}
        </section>
      )}

      {/* Transcript Section */}
      <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-bold text-[#1a1714]">Transcript</h2>
            {latestTranscript?.detected_language && (
              <StatusBadge value="inferred" label={latestTranscript.detected_language} />
            )}
            {latestTranscript?.confidence_score != null && (
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-mono font-semibold ${
                  latestTranscript.confidence_score < 0.72
                    ? 'bg-[#fbf3df] text-[#9b6a0a] border border-[#d79921]/40'
                    : 'bg-[#689d6a]/15 text-[#2d573d] border border-[#689d6a]/30'
                }`}
              >
                {Math.round(latestTranscript.confidence_score * 100)}% conf.
              </span>
            )}
            {latestTranscript?.is_user_edited && (
              <StatusBadge value="pending" label="User Edited" />
            )}
          </div>
          {latestTranscript && (
            <div className="flex items-center gap-2">
              {latestTranscript.is_user_edited && (
                <button
                  type="button"
                  onClick={() => setShowRawTranscript((v) => !v)}
                  className="text-xs font-medium text-[#5a5148] hover:underline"
                >
                  {showRawTranscript ? 'Hide Original' : 'View Original Raw'}
                </button>
              )}
              {aiStatus?.llm_configured && (
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => void handleReextract()}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#d95314]/30 bg-[#ff7a3a]/12 px-3 py-1.5 text-xs font-semibold text-[#d95314] hover:bg-[#ff7a3a]/20"
                >
                  <Sparkles className="h-3.5 w-3.5" /> Re-extract Report
                </button>
              )}
            </div>
          )}
        </div>

        {latestTranscript ? (
          <>
            {showRawTranscript && (
              <div className="rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#f7f3ec] p-3 text-xs text-[#5a5148]">
                <p className="font-semibold text-[#2e2a27] mb-1">Immutable Original Transcript:</p>
                <p className="whitespace-pre-wrap">{latestTranscript.raw_text}</p>
              </div>
            )}
            <textarea
              rows={4}
              value={transcriptDraft}
              onChange={(e) => setTranscriptDraft(e.target.value)}
              className="w-full rounded-[12px] border border-[rgba(26,23,20,0.15)] px-3.5 py-2.5 text-sm leading-relaxed focus:border-[#d95314] focus:outline-none"
            />
            {latestTranscript.uncertain_segments_json.length > 0 && (
              <div className="rounded-lg border border-[#d79921]/35 bg-[#fbf3df] p-3 text-xs text-[#1a1714]">
                <p className="font-semibold mb-1">Unclear audio segments flagged:</p>
                <ul className="list-disc pl-4 space-y-0.5">
                  {latestTranscript.uncertain_segments_json.map((s, i) => (
                    <li key={i}>
                      {s.text ? `“${s.text}” — ` : ''}
                      {s.reason}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <div className="flex justify-end">
              <button
                type="button"
                disabled={saving}
                onClick={() => void handleSaveTranscriptEdit()}
                className="inline-flex items-center gap-1.5 rounded-[12px] border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3.5 py-1.5 text-xs font-semibold text-[#2e2a27] hover:bg-[#f7f3ec]"
              >
                <Save className="h-3.5 w-3.5" /> Save Transcript Corrections
              </button>
            </div>
          </>
        ) : (
          <div className="space-y-3">
            <p className="text-xs text-[#5a5148]">
              No transcript yet. If AI transcription is unavailable or pending, you can paste/type
              the visit transcript manually below.
            </p>
            <textarea
              rows={3}
              value={manualTranscriptInput}
              onChange={(e) => setManualTranscriptInput(e.target.value)}
              placeholder="Enter Hindi, English, or Hinglish visit notes..."
              className="w-full rounded-[12px] border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm"
            />
            <div className="flex justify-end">
              <button
                type="button"
                disabled={!manualTranscriptInput.trim() || saving}
                onClick={() => void handleSubmitManualTranscript()}
                className="rounded-[12px] bg-[#1a1714] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1a1714] disabled:opacity-50"
              >
                Save Transcript
              </button>
            </div>
          </div>
        )}
      </section>

      {/* Report Editor or Start Manual Report */}
      {reportDraft && visit.latest_report ? (
        <>
          <ReportQualityPanel
            visitId={visit.id}
            quality={visit.latest_report.quality_check_json}
            reportDraft={reportDraft}
            onUpdated={(updated) => {
              setVisit(updated)
              if (updated.latest_report) {
                setReportDraft(
                  (updated.latest_report.confirmed_json ||
                    updated.latest_report.structured_json) as VisitReportSchema
                )
              }
              flashSuccess('Clarifications saved and report quality updated.')
            }}
          />
          <ReportEditor
            report={reportDraft}
            sourceMode={visit.latest_report.source_mode}
            modelName={visit.latest_report.model_name}
            warnings={visit.latest_report.extraction_warnings_json}
            saving={saving}
            onChange={setReportDraft}
            onSaveDraft={() => void handleSaveDraftReport()}
          />
        </>
      ) : (
        <div className="rounded-[14px] border border-dashed border-[rgba(26,23,20,0.22)] bg-[#fffdf8] p-6 text-center space-y-3">
          <p className="text-sm font-medium text-[#2e2a27]">No structured visit report yet.</p>
          <p className="text-xs text-[#5a5148] max-w-md mx-auto">
            {aiStatus?.llm_configured
              ? 'Process the audio or extract from the transcript above to generate an AI-structured report.'
              : 'No LLM API key is configured for auto-extraction. You can draft a clearly-labeled manual structured report now.'}
          </p>
          <button
            type="button"
            onClick={() => void handleStartManualReport()}
            className="inline-flex items-center gap-1.5 rounded-[12px] border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-4 py-2 text-xs font-semibold text-[#2e2a27] hover:bg-[#f7f3ec]"
          >
            Create Manual Report Draft
          </button>
        </div>
      )}

      {/* Customer Matching & Confirm Panel */}
      {reportDraft && (
        <section className="rounded-[14px] border-2 border-[#1a1714]/20 bg-[#fffdf8] p-4 sm:p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Store className="h-5 w-5 text-[#1a1714]" />
            <div>
              <h2 className="text-base font-bold text-[#1a1714]">
                {visit.status === 'confirmed'
                  ? 'Confirmed Customer & Database Sync'
                  : 'Review, Match Customer & Confirm Report'}
              </h2>
              <p className="text-xs text-[#5a5148]">
                Confirming saves this report to the customer history and creates trackable action
                items and commitments.
              </p>
            </div>
          </div>

          {matchResult && matchResult.candidates.length > 0 && !selectedCustomerId && (
            <div className="rounded-[12px] border border-[#d95314]/30 bg-[#f7f3ec] p-3 space-y-2">
              <p className="text-xs font-semibold text-[#1a1714]">
                Suggested existing customer matches for “{matchResult.query}”:
              </p>
              <div className="flex flex-wrap gap-2">
                {matchResult.candidates.map((cand) => (
                  <button
                    key={cand.customer_id}
                    type="button"
                    onClick={() => {
                      setSelectedCustomerId(cand.customer_id)
                      setCreateNewCustomer(false)
                    }}
                    className="rounded-lg border border-[#d95314]/45 bg-[#fffdf8] px-3 py-1.5 text-xs font-semibold text-[#1a1714] hover:bg-[#ff7a3a]/20"
                  >
                    {cand.name} ({Math.round(cand.similarity_score * 100)}% match)
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="text-xs font-semibold text-[#5a5148]">Link to Existing Customer</label>
              <select
                value={selectedCustomerId}
                disabled={createNewCustomer}
                onChange={(e) => setSelectedCustomerId(e.target.value)}
                className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3 py-2 text-sm disabled:bg-[#ebe5da]"
              >
                <option value="">-- Select customer --</option>
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} {c.city ? `(${c.city})` : ''}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end pb-1.5">
              <label className="inline-flex items-center gap-2 text-sm font-medium text-[#2e2a27] cursor-pointer">
                <input
                  type="checkbox"
                  checked={createNewCustomer}
                  onChange={(e) => {
                    setCreateNewCustomer(e.target.checked)
                    if (e.target.checked) setSelectedCustomerId('')
                  }}
                  className="rounded border-[rgba(26,23,20,0.22)] text-[#d95314]"
                />
                <UserPlus className="h-4 w-4 text-[#d95314]" /> Create a new customer record
              </label>
            </div>
          </div>

          {createNewCustomer && (
            <div className="grid gap-3 rounded-[12px] bg-[#f7f3ec] p-3.5 sm:grid-cols-3">
              <div>
                <label className="text-xs font-medium text-[#5a5148]">New Customer Name</label>
                <input
                  type="text"
                  value={newCustomerName}
                  onChange={(e) => setNewCustomerName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-[#5a5148]">Type</label>
                <select
                  value={newCustomerType}
                  onChange={(e) => setNewCustomerType(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3 py-1.5 text-sm"
                >
                  <option value="retail_shop">Retail Shop</option>
                  <option value="pharmacy">Pharmacy</option>
                  <option value="doctor">Doctor / Clinic</option>
                  <option value="insurance_site">Insurance Site</option>
                  <option value="corporate">Corporate</option>
                </select>
              </div>
              <div>
                <label className="text-xs font-medium text-[#5a5148]">City</label>
                <input
                  type="text"
                  value={newCustomerCity}
                  onChange={(e) => setNewCustomerCity(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3 py-1.5 text-sm"
                />
              </div>
            </div>
          )}

          {!createNewCustomer && (selectedCustomerId || visit.customer_id) && (
            <ReconciliationPanel
              visitId={visit.id}
              customerId={selectedCustomerId || visit.customer_id}
              hasReport={Boolean(visit.latest_report)}
              refreshKey={reconcileRefreshKey}
              onSelectionChange={setPendingReconciliations}
            />
          )}

          {visit.possible_duplicate_of_id && (
            <label className="flex items-center gap-2 text-xs font-medium text-[#cc241d] cursor-pointer">
              <input
                type="checkbox"
                checked={ignoreDupWarning}
                onChange={(e) => setIgnoreDupWarning(e.target.checked)}
                className="rounded border-red-300"
              />
              Acknowledge duplicate warning and save this visit separately
            </label>
          )}

          <div className="flex justify-end">
            <button
              type="button"
              disabled={confirming}
              onClick={() => void handleConfirmReport()}
              className="inline-flex items-center gap-2 rounded-[14px] bg-[#427b58] px-6 py-3 text-sm font-bold text-white shadow-sm hover:bg-[#356346] disabled:opacity-50"
            >
              <CheckCircle2 className="h-4 w-4" />
              {confirming
                ? 'Saving...'
                : visit.status === 'confirmed'
                  ? 'Re-confirm & Sync Updates'
                  : 'Confirm Report & Update Records'}
            </button>
          </div>
        </section>
      )}

      {/* Follow-up Message Generator */}
      <FollowUpPanel
        visitId={visit.id}
        customerPhone={visit.customer_phone}
        customerEmail={visit.customer_email}
        messages={visit.follow_up_messages}
        hasReport={Boolean(visit.latest_report)}
        onUpdated={() => void loadVisit()}
      />
    </div>
  )
}
