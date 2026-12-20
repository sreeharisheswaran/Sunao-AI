import { AlertTriangle, CheckCircle2 } from 'lucide-react'
import { useAuth } from '../lib/auth'

export function AiStatusBanner({ compact = false }: { compact?: boolean }) {
  const { aiStatus } = useAuth()
  if (!aiStatus || aiStatus.ai_configured) return null

  if (aiStatus.stt_configured && !aiStatus.llm_configured) {
    return (
      <div className="flex items-start gap-3 rounded-[12px] border border-[#689d6a]/35 bg-[#689d6a]/10 px-4 py-3 text-sm text-[#1a1714]">
        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#427b58]" />
        <div className="flex-1">
          <p className="font-semibold">
            Live Transcription Ready ({aiStatus.stt_provider} · {aiStatus.transcription_model})
          </p>
          {!compact && (
            <p className="mt-0.5 text-[#2e2a27]">
              Voice notes transcribe automatically in Hindi, English, or Hinglish. To also
              auto-generate structured reports and AI follow-ups, add{' '}
              <code className="rounded bg-[#1a1714]/8 px-1.5 py-0.5 font-mono text-xs">
                OPENAI_API_KEY
              </code>{' '}
              or a compatible LLM (
              <code className="rounded bg-[#1a1714]/8 px-1.5 py-0.5 font-mono text-xs">
                LLM_BASE_URL
              </code>{' '}
              +{' '}
              <code className="rounded bg-[#1a1714]/8 px-1.5 py-0.5 font-mono text-xs">
                LLM_API_KEY
              </code>{' '}
              +{' '}
              <code className="rounded bg-[#1a1714]/8 px-1.5 py-0.5 font-mono text-xs">
                LLM_MODEL
              </code>
              ) in{' '}
              <code className="rounded bg-[#1a1714]/8 px-1.5 py-0.5 font-mono text-xs">
                backend/.env
              </code>
              .
            </p>
          )}
        </div>
      </div>
    )
  }

  return (
    <div className="flex items-start gap-3 rounded-[12px] border border-[#d79921]/40 bg-[#fbf3df] px-4 py-3 text-sm text-[#1a1714]">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#b57614]" />
      <div className="flex-1">
        <p className="font-semibold">AI Speech / LLM Keys Not Configured</p>
        {!compact && (
          <p className="mt-0.5 text-[#2e2a27]">
            Audio recording, secure uploads, manual transcripts, report review, database updates,
            and dashboards work live. Add{' '}
            <code className="rounded bg-[#1a1714]/8 px-1.5 py-0.5 font-mono text-xs">
              DEEPGRAM_API_KEY
            </code>{' '}
            (Nova-3 Hinglish transcription) and/or{' '}
            <code className="rounded bg-[#1a1714]/8 px-1.5 py-0.5 font-mono text-xs">
              OPENAI_API_KEY
            </code>{' '}
            in{' '}
            <code className="rounded bg-[#1a1714]/8 px-1.5 py-0.5 font-mono text-xs">
              backend/.env
            </code>
            .
          </p>
        )}
      </div>
    </div>
  )
}
