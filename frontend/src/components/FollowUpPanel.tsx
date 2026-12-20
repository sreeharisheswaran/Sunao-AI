import { useState } from 'react'
import {
  Check,
  Copy,
  ExternalLink,
  Mail,
  MessageSquare,
  Send,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { apiRequest } from '../lib/api'
import { useAuth } from '../lib/auth'
import type { ChannelType, FollowUpMessage, LanguagePref } from '../types'
import { ErrorBanner } from './ErrorBanner'
import { StatusBadge } from './StatusBadge'

export function FollowUpPanel({
  visitId,
  customerPhone,
  customerEmail,
  messages,
  hasReport,
  onUpdated,
}: {
  visitId: string
  customerPhone: string | null
  customerEmail: string | null
  messages: FollowUpMessage[]
  hasReport: boolean
  onUpdated: () => void
}) {
  const { aiStatus } = useAuth()
  const [channel, setChannel] = useState<ChannelType>('whatsapp')
  const [language, setLanguage] = useState<LanguagePref>('hinglish')
  const [tone, setTone] = useState<'professional' | 'friendly'>('friendly')
  const [instruction, setInstruction] = useState('')
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [copiedId, setCopiedId] = useState<string | null>(null)
  const [editing, setEditing] = useState<Record<string, { subject: string; body: string }>>({})
  const [authChecked, setAuthChecked] = useState<Record<string, boolean>>({})
  const [manualBody, setManualBody] = useState('')
  const [showManualComposer, setShowManualComposer] = useState(false)

  const handleGenerate = async () => {
    setError(null)
    setGenerating(true)
    try {
      await apiRequest<FollowUpMessage>(`/visits/${visitId}/follow-ups/generate`, {
        method: 'POST',
        body: { channel, language, tone, custom_instruction: instruction || undefined },
      })
      onUpdated()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to draft follow-up message.')
    } finally {
      setGenerating(false)
    }
  }

  const handleSaveManual = async () => {
    if (!manualBody.trim()) return
    setError(null)
    try {
      await apiRequest<FollowUpMessage>(
        `/visits/${visitId}/follow-ups/manual?channel=${channel}&language=${language}&tone=${tone}`,
        { method: 'POST', body: { body: manualBody } }
      )
      setManualBody('')
      setShowManualComposer(false)
      onUpdated()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save manual draft.')
    }
  }

  const handleCopy = async (msg: FollowUpMessage) => {
    const text = msg.subject ? `Subject: ${msg.subject}\n\n${msg.body}` : msg.body
    await navigator.clipboard.writeText(text)
    setCopiedId(msg.id)
    setTimeout(() => setCopiedId(null), 2000)
    try {
      await apiRequest(`/follow-ups/${msg.id}/mark-copied`, { method: 'POST' })
      onUpdated()
    } catch {
      // clipboard copy still succeeded
    }
  }

  const handleSaveEdit = async (msg: FollowUpMessage) => {
    const draft = editing[msg.id]
    if (!draft) return
    setError(null)
    try {
      await apiRequest(`/follow-ups/${msg.id}`, {
        method: 'PATCH',
        body: { subject: draft.subject || null, body: draft.body },
      })
      setEditing((prev) => {
        const next = { ...prev }
        delete next[msg.id]
        return next
      })
      onUpdated()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update message.')
    }
  }

  const handleAuthorize = async (msg: FollowUpMessage, markSent = false) => {
    if (!authChecked[msg.id]) return
    setError(null)
    try {
      await apiRequest(`/follow-ups/${msg.id}/authorize`, {
        method: 'POST',
        body: { explicit_authorization: true, mark_sent_manually: markSent },
      })
      onUpdated()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not authorize message.')
    }
  }

  const deepLinkFor = (msg: FollowUpMessage): string | null => {
    const encoded = encodeURIComponent(msg.body)
    if (msg.channel === 'whatsapp') {
      const phoneDigits = (customerPhone || '').replace(/\D/g, '')
      return phoneDigits ? `https://wa.me/${phoneDigits}?text=${encoded}` : `https://wa.me/?text=${encoded}`
    }
    if (msg.channel === 'sms') {
      const phoneDigits = (customerPhone || '').replace(/[^\d+]/g, '')
      return `sms:${phoneDigits}?body=${encoded}`
    }
    if (msg.channel === 'email') {
      const subj = encodeURIComponent(msg.subject || 'Follow-up on our visit')
      return `mailto:${customerEmail || ''}?subject=${subj}&body=${encoded}`
    }
    return null
  }

  return (
    <section className="sunao-card p-4 sm:p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <MessageSquare className="h-5 w-5 text-[#d95314]" />
          <div>
            <h2 className="font-display text-xl font-semibold text-[#1a1714]">
              Follow-up Message Generator
            </h2>
            <p className="text-xs text-[#5a5148]">
              Messages are strictly drafts and are never sent automatically without your approval.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setShowManualComposer((v) => !v)}
          className="text-xs font-semibold text-[#d95314] hover:underline"
        >
          {showManualComposer ? 'Hide Manual Draft' : '+ Write Manually'}
        </button>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}

      {/* Controls */}
      <div className="grid gap-3 rounded-[12px] bg-[#f7f3ec] border border-[rgba(26,23,20,0.1)] p-3.5 sm:grid-cols-4">
        <div>
          <label className="text-xs font-medium text-[#5a5148]">Channel</label>
          <select
            value={channel}
            onChange={(e) => setChannel(e.target.value as ChannelType)}
            className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-2 text-sm"
          >
            <option value="whatsapp">WhatsApp</option>
            <option value="sms">SMS</option>
            <option value="email">Email</option>
          </select>
        </div>
        <div>
          <label className="text-xs font-medium text-[#5a5148]">Language</label>
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value as LanguagePref)}
            className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-2 text-sm"
          >
            <option value="hinglish">Hinglish</option>
            <option value="english">English</option>
            <option value="hindi">Hindi (Devanagari)</option>
          </select>
        </div>
        <div>
          <label className="text-xs font-medium text-[#5a5148]">Tone</label>
          <select
            value={tone}
            onChange={(e) => setTone(e.target.value as 'professional' | 'friendly')}
            className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-2 text-sm"
          >
            <option value="friendly">Friendly</option>
            <option value="professional">Professional</option>
          </select>
        </div>
        <div className="flex items-end">
          <button
            type="button"
            disabled={generating || !hasReport || !aiStatus?.llm_configured}
            onClick={() => void handleGenerate()}
            title={!aiStatus?.llm_configured ? 'Requires OPENAI_API_KEY or LLM_BASE_URL + LLM_API_KEY in backend/.env' : undefined}
            className="sunao-btn-dark w-full !py-2 !px-4 !text-sm"
          >
            <Sparkles className="h-4 w-4 text-[#ff7a3a]" />
            {generating ? 'Drafting...' : 'Generate AI Draft'}
          </button>
        </div>
        <div className="sm:col-span-4">
          <input
            type="text"
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            placeholder="Optional nuance (e.g., 'Politely remind about invoice verification before dispatch')"
            className="w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-1.5 text-xs"
          />
        </div>
      </div>

      {showManualComposer && (
        <div className="space-y-2.5 rounded-[12px] border border-[rgba(26,23,20,0.15)] p-3.5">
          <textarea
            rows={4}
            value={manualBody}
            onChange={(e) => setManualBody(e.target.value)}
            placeholder="Write a personalized follow-up draft..."
            className="w-full rounded-lg border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm"
          />
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => void handleSaveManual()}
              className="rounded-[12px] bg-[#1a1714] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#2b2621]"
            >
              Save Manual Draft
            </button>
          </div>
        </div>
      )}

      {/* Existing Drafts */}
      {messages.length === 0 ? (
        <p className="text-sm text-[#5a5148]/75 italic text-center py-4">
          No follow-up drafts yet. Generate an AI draft or write one manually.
        </p>
      ) : (
        <div className="space-y-4">
          {messages.map((msg) => {
            const editState = editing[msg.id]
            const isApproved = msg.status === 'authorized' || msg.status === 'sent_manually'
            const link = deepLinkFor(msg)

            return (
              <div key={msg.id} className="rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex items-center gap-1 rounded-md bg-[#ebe5da] px-2 py-0.5 text-xs font-semibold text-[#2e2a27] uppercase">
                      {msg.channel === 'email' ? <Mail className="h-3 w-3" /> : <Send className="h-3 w-3" />}
                      {msg.channel}
                    </span>
                    <StatusBadge value={msg.language} />
                    <StatusBadge value={msg.tone} />
                    <StatusBadge value={msg.status} />
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => void handleCopy(msg)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-2.5 py-1.5 text-xs font-semibold text-[#2e2a27] hover:bg-[#f7f3ec]"
                    >
                      {copiedId === msg.id ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-[#427b58]" /> Copied
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" /> Copy
                        </>
                      )}
                    </button>
                    {!editState && (
                      <button
                        type="button"
                        onClick={() =>
                          setEditing((prev) => ({
                            ...prev,
                            [msg.id]: { subject: msg.subject || '', body: msg.body },
                          }))
                        }
                        className="text-xs font-medium text-[#d95314] hover:underline"
                      >
                        Edit
                      </button>
                    )}
                  </div>
                </div>

                {editState ? (
                  <div className="space-y-2">
                    {msg.channel === 'email' && (
                      <input
                        type="text"
                        value={editState.subject}
                        onChange={(e) =>
                          setEditing((prev) => ({
                            ...prev,
                            [msg.id]: { ...editState, subject: e.target.value },
                          }))
                        }
                        placeholder="Email subject"
                        className="w-full rounded-lg border border-[rgba(26,23,20,0.15)] px-3 py-1.5 text-sm font-medium"
                      />
                    )}
                    <textarea
                      rows={5}
                      value={editState.body}
                      onChange={(e) =>
                        setEditing((prev) => ({
                          ...prev,
                          [msg.id]: { ...editState, body: e.target.value },
                        }))
                      }
                      className="w-full rounded-lg border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm"
                    />
                    <div className="flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() =>
                          setEditing((prev) => {
                            const next = { ...prev }
                            delete next[msg.id]
                            return next
                          })
                        }
                        className="rounded-lg border border-[rgba(26,23,20,0.15)] px-3 py-1 text-xs font-medium"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleSaveEdit(msg)}
                        className="rounded-lg bg-[#1a1714] px-3 py-1 text-xs font-semibold text-white hover:bg-[#2b2621]"
                      >
                        Save Edits
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="rounded-lg bg-[#f7f3ec] p-3 text-sm text-[#1a1714] whitespace-pre-wrap leading-relaxed">
                    {msg.subject && (
                      <p className="mb-2 font-semibold text-[#1a1714]">Subject: {msg.subject}</p>
                    )}
                    {msg.body}
                  </div>
                )}

                {/* Explicit Authorization Controls (Never Auto-Sent) */}
                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[rgba(26,23,20,0.09)] pt-3">
                  {!isApproved ? (
                    <label className="flex items-center gap-2 text-xs text-[#5a5148] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={Boolean(authChecked[msg.id])}
                        onChange={(e) =>
                          setAuthChecked((prev) => ({ ...prev, [msg.id]: e.target.checked }))
                        }
                        className="rounded border-[rgba(26,23,20,0.22)] text-[#d95314]"
                      />
                      I reviewed this message and authorize manual sharing.
                    </label>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#427b58]">
                      <ShieldCheck className="h-4 w-4" /> Approved for manual sharing
                    </span>
                  )}

                  <div className="flex flex-wrap items-center gap-2">
                    {!isApproved && (
                      <button
                        type="button"
                        disabled={!authChecked[msg.id]}
                        onClick={() => void handleAuthorize(msg, false)}
                        className="rounded-lg bg-[#427b58] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#356346] disabled:opacity-40"
                      >
                        Approve Draft
                      </button>
                    )}
                    {isApproved && link && (
                      <a
                        href={link}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 rounded-lg bg-[#1a1714] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#1a1714]"
                      >
                        Open in {msg.channel === 'email' ? 'Email App' : msg.channel === 'sms' ? 'SMS' : 'WhatsApp'}
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}
