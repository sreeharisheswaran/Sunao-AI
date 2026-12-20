import { Check, Loader2 } from 'lucide-react'

const STEPS = [
  { key: 'uploaded', label: 'Uploaded' },
  { key: 'transcribing', label: 'Transcribing' },
  { key: 'extracting', label: 'AI Report' },
  { key: 'needs_review', label: 'Review' },
  { key: 'confirmed', label: 'Saved' },
]

export function PipelineStepper({
  visitStatus,
  recordingStatus,
}: {
  visitStatus: string
  recordingStatus?: string
}) {
  let activeIndex = 0
  if (visitStatus === 'confirmed') activeIndex = 5
  else if (visitStatus === 'needs_review') activeIndex = 3
  else if (visitStatus === 'processing') {
    activeIndex = recordingStatus === 'extracting' ? 2 : 1
  } else if (recordingStatus === 'uploaded') {
    activeIndex = 1
  } else if (visitStatus === 'failed') {
    activeIndex = recordingStatus === 'extracting' ? 2 : 1
  }

  return (
    <div className="flex items-center justify-between gap-1 overflow-x-auto pb-1">
      {STEPS.map((step, idx) => {
        const done = idx < activeIndex
        const active = idx === activeIndex
        const failed = visitStatus === 'failed' && active
        return (
          <div key={step.key} className="flex flex-1 items-center gap-2">
            <div className="flex flex-col items-center gap-1 min-w-[64px]">
              <div
                className={`flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold ${
                  done
                    ? 'bg-[#427b58] text-[#fffdf8]'
                    : failed
                      ? 'bg-[#cc241d]/12 border border-[#cc241d] text-[#cc241d]'
                      : active
                        ? 'bg-[#1a1714] text-[#ff7a3a]'
                        : 'border border-[rgba(26,23,20,0.2)] bg-[#f7f3ec] text-[#5a5148]'
                }`}
              >
                {done ? (
                  <Check className="h-3.5 w-3.5" />
                ) : active && visitStatus === 'processing' ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  idx + 1
                )}
              </div>
              <span
                className={`text-[11px] font-semibold whitespace-nowrap ${
                  done
                    ? 'text-[#427b58]'
                    : failed
                      ? 'text-[#cc241d]'
                      : active
                        ? 'text-[#d95314]'
                        : 'text-[#5a5148]/70'
                }`}
              >
                {step.label}
              </span>
            </div>
            {idx < STEPS.length - 1 && (
              <div
                className={`h-0.5 flex-1 -mt-4 rounded ${
                  idx < activeIndex ? 'bg-[#427b58]' : 'bg-[rgba(26,23,20,0.14)]'
                }`}
              />
            )}
          </div>
        )
      })}
    </div>
  )
}
