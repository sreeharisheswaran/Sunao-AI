import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, CheckCircle2, CloudOff, FileText, Loader2, Mic, RefreshCw, Trash2 } from 'lucide-react'
import { apiRequest } from '../lib/api'
import { useAuth } from '../lib/auth'
import { formatDuration, todayIsoDate } from '../lib/format'
import {
  enqueueOfflineRecording,
  listOfflineRecordings,
  recoverInterruptedUploads,
  removeOfflineRecording,
  updateOfflineRecording,
  type QueuedRecordingRecord,
} from '../lib/offlineQueue'
import type { Customer, VisitDetail } from '../types'
import { AiStatusBanner } from '../components/AiStatusBanner'
import { AudioRecorder, type CapturedAudio } from '../components/AudioRecorder'
import { ErrorBanner } from '../components/ErrorBanner'

export function RecordVisitPage() {
  const { user, aiStatus } = useAuth()
  const navigate = useNavigate()

  const [mode, setMode] = useState<'voice' | 'text'>('voice')
  const [customers, setCustomers] = useState<Customer[]>([])
  const [customerId, setCustomerId] = useState('')
  const [visitDate, setVisitDate] = useState(todayIsoDate())
  const [visitCategory, setVisitCategory] = useState('sales_visit')
  const [locationText, setLocationText] = useState('')
  const [languageHint, setLanguageHint] = useState('')
  const [captured, setCaptured] = useState<CapturedAudio | null>(null)
  const [manualText, setManualText] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [statusLabel, setStatusLabel] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [isOnline, setIsOnline] = useState(() => (typeof navigator !== 'undefined' ? navigator.onLine : true))
  const [queuedItems, setQueuedItems] = useState<QueuedRecordingRecord[]>([])
  const [syncingQueue, setSyncingQueue] = useState(false)
  const syncMutexRef = useRef(false)
  const inFlightItemIdsRef = useRef<Set<string>>(new Set())
  // Persistent client idempotency keys reused across online attempts, offline fallback & retries
  const activeVisitReqIdRef = useRef<string | null>(null)
  const activeAudioUploadIdRef = useRef<string | null>(null)

  const makeClientId = (prefix: string) =>
    typeof crypto !== 'undefined' && crypto.randomUUID
      ? `${prefix}_${crypto.randomUUID()}`
      : `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2)}`

  const resetSubmissionKeys = () => {
    activeVisitReqIdRef.current = null
    activeAudioUploadIdRef.current = null
  }

  const refreshQueue = useCallback(async () => {
    if (!user) return
    const items = await listOfflineRecordings(user.organization_id, user.id)
    setQueuedItems(items)
  }, [user])

  useEffect(() => {
    apiRequest<Customer[]>('/customers')
      .then(setCustomers)
      .catch(() => {})
    if (user) {
      void recoverInterruptedUploads(user.organization_id, user.id).then(refreshQueue)
    }
  }, [user, refreshQueue])

  const syncSingleItem = useCallback(
    async (item: QueuedRecordingRecord) => {
      // Strict session isolation: never upload another user's/org's queued recording
      if (!user || item.userId !== user.id || item.organizationId !== user.organization_id) {
        return null
      }
      if (inFlightItemIdsRef.current.has(item.id)) {
        return null
      }
      inFlightItemIdsRef.current.add(item.id)
      await updateOfflineRecording(item.id, {
        status: 'uploading',
        attempts: item.attempts + 1,
        lastError: null,
      })
      await refreshQueue()
      try {
        // Stable client_request_id guarantees retries reuse the existing VisitRecord
        const visit = await apiRequest<VisitDetail>('/visits', {
          method: 'POST',
          body: {
            customer_id: item.customerId || null,
            visit_date: item.visitDate,
            visit_category: item.visitCategory,
            location_text: item.locationText || null,
            source_type: item.source,
            client_request_id: item.clientRequestId,
            recording_started_at: item.recordingStartedAt || null,
            recording_completed_at: item.recordingCompletedAt || null,
          },
        })
        const form = new FormData()
        form.append('file', item.blob, item.filename)
        if (item.languageHint) form.append('language_hint', item.languageHint)
        if (item.durationSeconds > 0) {
          form.append('duration_seconds', String(item.durationSeconds))
        }
        form.append('client_upload_id', item.clientUploadId)
        form.append('auto_process', String(Boolean(aiStatus?.stt_configured)))
        await apiRequest(`/visits/${visit.id}/audio`, { method: 'POST', body: form })
        await removeOfflineRecording(item.id)
        await refreshQueue()
        return visit.id
      } catch (err) {
        await updateOfflineRecording(item.id, {
          status: 'failed',
          lastError: err instanceof Error ? err.message : 'Upload failed — retry when online.',
        })
        await refreshQueue()
        return null
      } finally {
        inFlightItemIdsRef.current.delete(item.id)
      }
    },
    [user, aiStatus?.stt_configured, refreshQueue]
  )

  const handleSyncAll = useCallback(async () => {
    if (!user || syncMutexRef.current || !navigator.onLine) return
    syncMutexRef.current = true
    setSyncingQueue(true)
    setError(null)
    try {
      const items = await listOfflineRecordings(user.organization_id, user.id)
      let okCount = 0
      for (const item of items) {
        const vid = await syncSingleItem(item)
        if (vid) okCount += 1
      }
      if (okCount > 0) {
        setNotice(`Synced ${okCount} queued recording(s) to Sunao server.`)
      }
    } finally {
      syncMutexRef.current = false
      setSyncingQueue(false)
    }
  }, [user, syncSingleItem])

  useEffect(() => {
    const onOnline = () => {
      setIsOnline(true)
      void handleSyncAll()
    }
    const onOffline = () => setIsOnline(false)
    window.addEventListener('online', onOnline)
    window.addEventListener('offline', onOffline)
    return () => {
      window.removeEventListener('online', onOnline)
      window.removeEventListener('offline', onOffline)
    }
  }, [handleSyncAll])

  const saveCapturedOffline = async (audio: CapturedAudio) => {
    if (!user) return
    const visitReqId = activeVisitReqIdRef.current || makeClientId('visit')
    const audioUpId = activeAudioUploadIdRef.current || makeClientId('audio')
    await enqueueOfflineRecording({
      clientRequestId: visitReqId,
      clientUploadId: audioUpId,
      organizationId: user.organization_id,
      userId: user.id,
      customerId: customerId || null,
      visitDate,
      visitCategory,
      locationText: locationText.trim() || null,
      languageHint,
      filename: audio.filename,
      mimeType: audio.mimeType,
      durationSeconds: audio.durationSeconds,
      recordingStartedAt: audio.recordingStartedAt || null,
      recordingCompletedAt: audio.recordingCompletedAt || null,
      source: audio.source,
      blob: audio.blob,
    })
    resetSubmissionKeys()
    await refreshQueue()
    setCaptured(null)
    setNotice(
      'Saved locally on this device (pending upload). AI transcription and report extraction will run once connectivity returns.'
    )
  }

  const handleSubmit = async () => {
    setError(null)
    setNotice(null)
    if (mode === 'voice' && !captured) {
      setError('Please record a voice note or choose an audio file first.')
      return
    }
    if (mode === 'text' && !manualText.trim()) {
      setError('Please enter the visit transcript text first.')
      return
    }

    if (!activeVisitReqIdRef.current) activeVisitReqIdRef.current = makeClientId('visit')
    if (mode === 'voice' && !activeAudioUploadIdRef.current) {
      activeAudioUploadIdRef.current = makeClientId('audio')
    }

    if (mode === 'voice' && captured && !isOnline) {
      await saveCapturedOffline(captured)
      return
    }

    setSubmitting(true)
    try {
      setStatusLabel('Creating visit record...')
      const visit = await apiRequest<VisitDetail>('/visits', {
        method: 'POST',
        body: {
          customer_id: customerId || null,
          visit_date: visitDate,
          visit_category: visitCategory,
          location_text: locationText.trim() || null,
          client_request_id: activeVisitReqIdRef.current,
          recording_started_at: captured?.recordingStartedAt || null,
          recording_completed_at: captured?.recordingCompletedAt || null,
          source_type:
            mode === 'text'
              ? 'manual_transcript'
              : captured?.source === 'audio_upload'
                ? 'audio_upload'
                : 'voice_note',
        },
      })

      if (mode === 'voice' && captured) {
        setStatusLabel('Uploading audio securely...')
        const form = new FormData()
        form.append('file', captured.blob, captured.filename)
        if (languageHint) form.append('language_hint', languageHint)
        if (captured.durationSeconds > 0) {
          form.append('duration_seconds', String(captured.durationSeconds))
        }
        form.append('client_upload_id', activeAudioUploadIdRef.current || makeClientId('audio'))
        form.append('auto_process', String(Boolean(aiStatus?.stt_configured)))

        await apiRequest(`/visits/${visit.id}/audio`, {
          method: 'POST',
          body: form,
        })
      } else if (mode === 'text') {
        setStatusLabel(
          aiStatus?.llm_configured
            ? 'Extracting structured report...'
            : 'Saving transcript...'
        )
        await apiRequest(`/visits/${visit.id}/transcript`, {
          method: 'POST',
          body: {
            raw_text: manualText.trim(),
            detected_language: languageHint === 'hi' ? 'Hindi' : languageHint === 'en' ? 'English' : 'Hinglish',
            run_ai_extraction: Boolean(aiStatus?.llm_configured),
          },
        })
      }

      resetSubmissionKeys()
      navigate(`/visits/${visit.id}`)
    } catch (err) {
      if (mode === 'voice' && captured && err instanceof TypeError) {
        await saveCapturedOffline(captured)
      } else {
        setError(err instanceof Error ? err.message : 'Failed to submit visit.')
      }
    } finally {
      setSubmitting(false)
      setStatusLabel('')
    }
  }

  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <div>
        <h1 className="text-2xl font-display font-semibold tracking-tight text-[#1a1714]">Record Field Visit</h1>
        <p className="mt-1 text-sm text-[#5a5148]">
          Speak naturally in Hindi, English, or Hinglish. Review and confirm before anything is finalized.
        </p>
      </div>

      <AiStatusBanner />
      {!isOnline && (
        <div className="flex items-start gap-2.5 rounded-[12px] border border-[#d79921]/45 bg-[#fbf3df] px-4 py-3 text-xs text-[#694808]">
          <CloudOff className="h-4 w-4 shrink-0 mt-0.5 text-[#b57614]" />
          <div>
            <p className="font-semibold">Offline mode — safe local capture active</p>
            <p className="mt-0.5">
              Voice recordings are stored locally in this browser (scoped to your account) and queued
              for upload. AI transcription and structured extraction require connectivity.
            </p>
          </div>
        </div>
      )}
      {notice && (
        <div className="flex items-center gap-2 rounded-[12px] border border-[#689d6a]/35 bg-[#689d6a]/12 px-4 py-3 text-xs font-medium text-[#2d573d]">
          <CheckCircle2 className="h-4 w-4 text-[#427b58]" /> {notice}
        </div>
      )}
      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}

      {queuedItems.length > 0 && (
        <section className="rounded-[14px] border border-[#d79921]/35 bg-[#fffdf8] p-4 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs font-bold text-[#1a1714]">
              Offline Recording Queue ({queuedItems.length})
            </p>
            <button
              type="button"
              disabled={!isOnline || syncingQueue}
              onClick={() => void handleSyncAll()}
              className="inline-flex items-center gap-1 rounded-lg bg-[#1a1714] px-3 py-1.5 text-[11px] font-semibold text-white disabled:opacity-50"
            >
              <RefreshCw className={`h-3 w-3 ${syncingQueue ? 'animate-spin' : ''}`} />
              {syncingQueue ? 'Syncing...' : 'Sync Now'}
            </button>
          </div>
          <div className="space-y-1.5">
            {queuedItems.map((item) => (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[rgba(26,23,20,0.12)] bg-[#f7f3ec]/60 px-3 py-2 text-xs"
              >
                <div className="min-w-0">
                  <p className="font-medium text-[#1a1714] truncate">
                    {item.filename} ({formatDuration(item.durationSeconds)})
                  </p>
                  <p className="text-[11px] text-[#5a5148]">
                    {item.visitDate} ·{' '}
                    {item.status === 'uploading'
                      ? 'Uploading...'
                      : item.status === 'failed'
                        ? `Failed (${item.lastError || 'retry'})`
                        : 'Saved locally · Pending upload'}
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={!isOnline || item.status === 'uploading'}
                    onClick={() => void syncSingleItem(item)}
                    className="rounded-md border border-[rgba(26,23,20,0.2)] bg-white px-2 py-1 text-[11px] font-semibold text-[#1a1714] disabled:opacity-40"
                  >
                    Retry
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      if (window.confirm('Remove this locally queued recording permanently?')) {
                        void removeOfflineRecording(item.id).then(refreshQueue)
                      }
                    }}
                    className="rounded-md p-1 text-[#5a5148] hover:text-[#cc241d]"
                    aria-label="Delete queued recording"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Quick Metadata Row */}
      <div className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:p-5 grid gap-3 sm:grid-cols-2">
        <div>
          <label className="text-xs font-semibold text-[#5a5148]">
            Customer / Shop (optional — AI can match later)
          </label>
          <select
            value={customerId}
            onChange={(e) => setCustomerId(e.target.value)}
            className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-2 text-sm focus:border-[#d95314] focus:outline-none"
          >
            <option value="">Auto-match from voice note</option>
            {customers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} {c.city ? `(${c.city})` : ''}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="text-xs font-semibold text-[#5a5148]">Visit Category</label>
          <select
            value={visitCategory}
            onChange={(e) => setVisitCategory(e.target.value)}
            className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-2 text-sm focus:border-[#d95314] focus:outline-none"
          >
            <option value="sales_visit">Sales Visit (FMCG / Retail)</option>
            <option value="follow_up">Follow-up Visit</option>
            <option value="collection">Payment Collection</option>
            <option value="doctor_call">Doctor / Pharmacy Call</option>
            <option value="inspection">Insurance Site Inspection</option>
            <option value="complaint">Complaint Resolution</option>
            <option value="other">Other</option>
          </select>
        </div>

        <div>
          <label className="text-xs font-semibold text-[#5a5148]">Visit Date</label>
          <input
            type="date"
            value={visitDate}
            onChange={(e) => setVisitDate(e.target.value)}
            className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm focus:border-[#d95314] focus:outline-none"
          />
        </div>

        <div>
          <label className="text-xs font-semibold text-[#5a5148]">Spoken Language</label>
          <select
            value={languageHint}
            onChange={(e) => setLanguageHint(e.target.value)}
            className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-2 text-sm focus:border-[#d95314] focus:outline-none"
          >
            <option value="">Auto / Mixed Hinglish (Recommended)</option>
            <option value="hi">Hindi</option>
            <option value="en">English</option>
          </select>
        </div>

        <div className="sm:col-span-2">
          <label className="text-xs font-semibold text-[#5a5148]">Location / Area (optional)</label>
          <input
            type="text"
            value={locationText}
            onChange={(e) => setLocationText(e.target.value)}
            placeholder="e.g., Sector 18 Market, Noida"
            className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm focus:border-[#d95314] focus:outline-none"
          />
        </div>
      </div>

      {/* Mode Switcher */}
      <div className="inline-flex rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-1">
        <button
          type="button"
          onClick={() => setMode('voice')}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition ${
            mode === 'voice' ? 'bg-[#1a1714] text-white' : 'text-[#5a5148] hover:bg-[#f7f3ec]'
          }`}
        >
          <Mic className="h-4 w-4" /> Voice Note / Audio
        </button>
        <button
          type="button"
          onClick={() => setMode('text')}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition ${
            mode === 'text' ? 'bg-[#1a1714] text-white' : 'text-[#5a5148] hover:bg-[#f7f3ec]'
          }`}
        >
          <FileText className="h-4 w-4" /> Paste / Type Transcript
        </button>
      </div>

      {/* Capture Area */}
      {mode === 'voice' ? (
        <AudioRecorder
          onAudioReady={(audio) => {
            if (!activeVisitReqIdRef.current) activeVisitReqIdRef.current = makeClientId('visit')
            if (!activeAudioUploadIdRef.current) activeAudioUploadIdRef.current = makeClientId('audio')
            setCaptured(audio)
          }}
          onClear={() => {
            resetSubmissionKeys()
            setCaptured(null)
          }}
          disabled={submitting}
        />
      ) : (
        <div className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="text-sm font-bold text-[#1a1714]">Visit Transcript</label>
            <button
              type="button"
              onClick={() =>
                setManualText(
                  'Aaj Sharma General Store visit kiya. Shopkeeper ne bola ki last order ka payment pending hai. Maine unko bataya ki payment kal tak clear ho jayega. Unhone 20 cartons ka next order confirm kiya hai, delivery Friday tak chahiye.'
                )
              }
              className="text-xs font-semibold text-[#d95314] hover:underline"
            >
              Insert sample Hinglish note
            </button>
          </div>
          <textarea
            rows={6}
            value={manualText}
            onChange={(e) => setManualText(e.target.value)}
            placeholder="Paste or type natural Hindi, English, or Hinglish visit notes..."
            className="w-full rounded-[12px] border border-[rgba(26,23,20,0.15)] px-3.5 py-2.5 text-sm leading-relaxed focus:border-[#d95314] focus:outline-none"
          />
        </div>
      )}

      {/* Submit Bar */}
      <div className="flex items-center justify-end gap-3 pt-2">
        <button
          type="button"
          disabled={submitting || (mode === 'voice' ? !captured : !manualText.trim())}
          onClick={() => void handleSubmit()}
          className="inline-flex w-full sm:w-auto items-center justify-center gap-2 rounded-[14px] bg-[#1a1714] px-6 py-3.5 text-sm font-bold text-white shadow-md shadow-[rgba(26,23,20,0.22)] hover:bg-[#2b2621] disabled:opacity-50"
        >
          {submitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" /> {statusLabel || 'Submitting...'}
            </>
          ) : (
            <>
              {mode === 'voice'
                ? !isOnline
                  ? 'Save Locally (Offline Queue)'
                  : aiStatus?.ai_configured
                    ? 'Upload & Generate AI Report'
                    : aiStatus?.stt_configured
                      ? `Upload & Transcribe (${aiStatus.stt_provider})`
                      : 'Save Audio Recording'
                : aiStatus?.llm_configured
                  ? 'Generate AI Visit Report'
                  : 'Save Transcript'}
              <ArrowRight className="h-4 w-4" />
            </>
          )}
        </button>
      </div>
    </div>
  )
}
