import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  Bot,
  Database,
  Loader2,
  Plus,
  Send,
  Sparkles,
  Trash2,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { apiRequest } from '../lib/api'
import { ErrorBanner } from '../components/ErrorBanner'
import { StatusBadge } from '../components/StatusBadge'

interface ChatSessionItem {
  id: string
  title: string
  updated_at: string
}

interface ChatRecordLink {
  id: string
  visit_id?: string
  customer_id?: string
  title: string
  subtitle: string
  status: string
  date: string
}

interface ChatMessageItem {
  id: string
  role: 'user' | 'assistant'
  content: string
  intent?: string | null
  source_mode?: string | null
  data_payload?: {
    headline_metrics?: Array<{ label: string; value: number | string }>
    records?: ChatRecordLink[]
    chart?: {
      title: string
      type: string
      xKey: string
      yKey: string
      data: Array<Record<string, string | number>>
    } | null
  } | null
  created_at: string
}

const SUGGESTED_QUESTIONS = [
  'How many field visits happened today?',
  'Which payments are overdue?',
  "Show today's confirmed orders.",
  "Which customers haven't been visited recently?",
  'Which employees have pending commitments?',
  'Which employees have incomplete reports?',
  'Show all follow-ups due tomorrow.',
  'Which customers require immediate attention?',
]

export function ManagerAssistantPage() {
  const [sessions, setSessions] = useState<ChatSessionItem[]>([])
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ChatMessageItem[]>([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const endRef = useRef<HTMLDivElement | null>(null)

  const loadSessions = () => {
    apiRequest<ChatSessionItem[]>('/assistant/sessions')
      .then(setSessions)
      .catch(() => {})
  }

  useEffect(() => {
    loadSessions()
  }, [])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  const openSession = async (sid: string) => {
    setError(null)
    try {
      const data = await apiRequest<{ id: string; messages: ChatMessageItem[] }>(
        `/assistant/sessions/${sid}`
      )
      setActiveSessionId(data.id)
      setMessages(data.messages)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load conversation.')
    }
  }

  const startNewChat = () => {
    setActiveSessionId(null)
    setMessages([])
    setError(null)
  }

  const deleteSession = async (sid: string) => {
    try {
      await apiRequest(`/assistant/sessions/${sid}`, { method: 'DELETE' })
      if (activeSessionId === sid) startNewChat()
      loadSessions()
    } catch {
      // ignore
    }
  }

  const askQuestion = async (qText?: string) => {
    const question = (qText ?? input).trim()
    if (!question || sending) return
    setError(null)
    setInput('')
    setSending(true)

    const optimisticUser: ChatMessageItem = {
      id: `temp-${Date.now()}`,
      role: 'user',
      content: question,
      created_at: new Date().toISOString(),
    }
    setMessages((prev) => [...prev, optimisticUser])

    try {
      const res = await apiRequest<{
        session_id: string
        session_title: string
        message: ChatMessageItem
      }>('/assistant/ask', {
        method: 'POST',
        body: { question, session_id: activeSessionId },
      })
      setActiveSessionId(res.session_id)
      setMessages((prev) => [...prev, res.message])
      loadSessions()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Assistant request failed.')
      setMessages((prev) => prev.filter((m) => m.id !== optimisticUser.id))
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="sunao-kicker">Conversational Manager Assistant</p>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-[#1a1714]">
            Ask Sunao about your field data
          </h1>
          <p className="text-sm text-[#5a5148]">
            Every answer is grounded in live, tenant-isolated database queries — never arbitrary SQL or fabricated numbers.
          </p>
        </div>
        <button type="button" onClick={startNewChat} className="sunao-btn-ghost !py-2 !px-3.5 !text-xs">
          <Plus className="h-3.5 w-3.5" /> New Chat
        </button>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Session History Sidebar */}
        <aside className="lg:col-span-3 sunao-card p-3.5 space-y-2 h-fit">
          <p className="px-2 text-[11px] font-semibold uppercase tracking-wider text-[#5a5148]">
            Recent Inquiries
          </p>
          {sessions.length === 0 ? (
            <p className="px-2 py-4 text-xs text-[#5a5148]/80 italic">No conversations yet.</p>
          ) : (
            <div className="space-y-1 max-h-[420px] overflow-y-auto">
              {sessions.map((s) => (
                <div
                  key={s.id}
                  className={`group flex items-center justify-between gap-1 rounded-[10px] px-2.5 py-2 text-xs transition ${
                    activeSessionId === s.id
                      ? 'bg-[#1a1714] text-[#ebdbb2]'
                      : 'text-[#2e2a27] hover:bg-[#f7f3ec]'
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => void openSession(s.id)}
                    className="flex-1 text-left truncate font-medium"
                  >
                    {s.title}
                  </button>
                  <button
                    type="button"
                    onClick={() => void deleteSession(s.id)}
                    aria-label="Delete conversation"
                    className="opacity-60 hover:opacity-100 hover:text-[#ff7a3a]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </aside>

        {/* Main Chat Surface */}
        <div className="lg:col-span-9 sunao-card flex flex-col min-h-[560px] overflow-hidden">
          <div className="flex-1 overflow-y-auto p-5 space-y-5 bg-[#fffdf8]">
            {messages.length === 0 && (
              <div className="py-6 space-y-5">
                <div className="flex items-center gap-3">
                  <div className="flex h-11 w-11 items-center justify-center rounded-[12px] bg-[#1a1714] text-[#ff7a3a]">
                    <Bot className="h-6 w-6" />
                  </div>
                  <div>
                    <h2 className="font-display text-xl font-semibold text-[#1a1714]">
                      What would you like to check?
                    </h2>
                    <p className="text-xs text-[#5a5148]">
                      Click a prompt below or type any question in natural language.
                    </p>
                  </div>
                </div>
                <div className="grid gap-2.5 sm:grid-cols-2">
                  {SUGGESTED_QUESTIONS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => void askQuestion(q)}
                      className="flex items-center justify-between gap-2 rounded-[12px] border border-[rgba(26,23,20,0.14)] bg-[#f7f3ec]/70 px-3.5 py-2.5 text-left text-xs font-medium text-[#1a1714] hover:border-[#d95314] hover:bg-[#fffdf8] transition"
                    >
                      <span>{q}</span>
                      <ArrowRight className="h-3.5 w-3.5 shrink-0 text-[#d95314]" />
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                {msg.role === 'user' ? (
                  <div className="max-w-[82%] rounded-[14px] bg-[#1a1714] px-4 py-3 text-sm text-[#fffdf8]">
                    {msg.content}
                  </div>
                ) : (
                  <div className="w-full max-w-[95%] rounded-[14px] border border-[rgba(26,23,20,0.14)] bg-[#f7f3ec]/70 p-4 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#1a1714]">
                        {msg.source_mode === 'ai_grounded' ? (
                          <Sparkles className="h-3.5 w-3.5 text-[#d95314]" />
                        ) : (
                          <Database className="h-3.5 w-3.5 text-[#427b58]" />
                        )}
                        Sunao Operations Assistant
                      </span>
                      <span className="rounded-full bg-[#689d6a]/15 px-2.5 py-0.5 font-mono text-[10px] font-medium text-[#427b58]">
                        {msg.source_mode === 'ai_grounded' ? 'AI Grounded on DB' : 'Verified DB Direct'}
                      </span>
                    </div>

                    <p className="text-sm leading-relaxed text-[#1a1714] whitespace-pre-wrap">
                      {msg.content}
                    </p>

                    {/* Headline Metrics */}
                    {msg.data_payload?.headline_metrics &&
                      msg.data_payload.headline_metrics.length > 0 && (
                        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                          {msg.data_payload.headline_metrics.map((m) => (
                            <div
                              key={m.label}
                              className="rounded-[10px] border border-[rgba(26,23,20,0.12)] bg-[#fffdf8] p-3"
                            >
                              <p className="text-[10px] font-semibold uppercase tracking-wide text-[#5a5148]">
                                {m.label}
                              </p>
                              <p className="mt-1 font-display text-2xl font-semibold text-[#1a1714]">
                                {m.value}
                              </p>
                            </div>
                          ))}
                        </div>
                      )}

                    {/* Inline Bar Chart */}
                    {msg.data_payload?.chart && msg.data_payload.chart.data.length > 0 && (
                      <div className="rounded-[12px] border border-[rgba(26,23,20,0.12)] bg-[#fffdf8] p-3.5">
                        <p className="mb-2 text-xs font-semibold text-[#5a5148]">
                          {msg.data_payload.chart.title}
                        </p>
                        <div className="h-44 w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={msg.data_payload.chart.data}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#e3dbcd" />
                              <XAxis dataKey={msg.data_payload.chart.xKey} tick={{ fontSize: 11, fill: '#5a5148' }} />
                              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#5a5148' }} />
                              <Tooltip
                                contentStyle={{
                                  backgroundColor: '#fffdf8',
                                  borderColor: 'rgba(26,23,20,0.18)',
                                  borderRadius: '10px',
                                  fontSize: '12px',
                                }}
                              />
                              <Bar
                                dataKey={msg.data_payload.chart.yKey}
                                fill="#ff7a3a"
                                radius={[4, 4, 0, 0]}
                              />
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    )}

                    {/* Supporting Records */}
                    {msg.data_payload?.records && msg.data_payload.records.length > 0 && (
                      <div className="space-y-1.5">
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-[#5a5148]">
                          Supporting Database Records ({msg.data_payload.records.length})
                        </p>
                        <div className="divide-y divide-[rgba(26,23,20,0.09)] rounded-[10px] border border-[rgba(26,23,20,0.12)] bg-[#fffdf8]">
                          {msg.data_payload.records.map((rec, idx) => {
                            const href = rec.visit_id
                              ? `/visits/${rec.visit_id}`
                              : rec.customer_id
                                ? `/customers/${rec.customer_id}`
                                : null
                            const inner = (
                              <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-xs">
                                <div className="min-w-0">
                                  <p className="font-semibold text-[#1a1714] truncate">{rec.title}</p>
                                  <p className="text-[#5a5148] truncate">{rec.subtitle}</p>
                                </div>
                                <div className="flex items-center gap-2 shrink-0">
                                  <span className="font-mono text-[11px] text-[#5a5148]">{rec.date}</span>
                                  <StatusBadge value={rec.status} />
                                </div>
                              </div>
                            )
                            return href ? (
                              <Link key={`${rec.id}-${idx}`} to={href} className="block hover:bg-[#f7f3ec]">
                                {inner}
                              </Link>
                            ) : (
                              <div key={`${rec.id}-${idx}`}>{inner}</div>
                            )
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}

            {sending && (
              <div className="flex items-center gap-2 text-xs font-medium text-[#d95314]">
                <Loader2 className="h-4 w-4 animate-spin" /> Querying verified records...
              </div>
            )}
            <div ref={endRef} />
          </div>

          {/* Input Bar */}
          <form
            onSubmit={(e) => {
              e.preventDefault()
              void askQuestion()
            }}
            className="flex items-center gap-2 border-t border-[rgba(26,23,20,0.12)] bg-[#f7f3ec] p-3"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask e.g. 'Which payments are overdue?' or 'Show today's confirmed orders'"
              className="flex-1 rounded-[12px] border border-[rgba(26,23,20,0.2)] bg-[#fffdf8] px-4 py-2.5 text-sm focus:border-[#d95314] focus:outline-none"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="sunao-btn-dark !py-2.5 !px-4 !text-sm"
            >
              <Send className="h-4 w-4 text-[#ff7a3a]" /> Ask
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
