import { humanizeLabel } from '../lib/format'

const STATUS_STYLES: Record<string, string> = {
  confirmed: 'bg-[#689d6a]/15 text-[#427b58] border-[#689d6a]/30',
  completed: 'bg-[#689d6a]/15 text-[#427b58] border-[#689d6a]/30',
  authorized: 'bg-[#689d6a]/15 text-[#427b58] border-[#689d6a]/30',
  sent_manually: 'bg-[#689d6a]/15 text-[#427b58] border-[#689d6a]/30',
  needs_review: 'bg-[#ff7a3a]/15 text-[#b5410e] border-[#d95314]/30',
  pending: 'bg-[#d79921]/15 text-[#8a5d00] border-[#d79921]/35',
  in_progress: 'bg-[#458588]/15 text-[#2d5d5f] border-[#458588]/30',
  processing: 'bg-[#458588]/15 text-[#2d5d5f] border-[#458588]/30',
  transcribing: 'bg-[#458588]/15 text-[#2d5d5f] border-[#458588]/30',
  extracting: 'bg-[#458588]/15 text-[#2d5d5f] border-[#458588]/30',
  copied: 'bg-[#458588]/15 text-[#2d5d5f] border-[#458588]/30',
  draft: 'bg-[#1a1714]/8 text-[#5a5148] border-[#1a1714]/15',
  archived: 'bg-[#1a1714]/8 text-[#5a5148] border-[#1a1714]/15',
  cancelled: 'bg-[#1a1714]/8 text-[#5a5148] border-[#1a1714]/15',
  overdue: 'bg-[#cc241d]/12 text-[#a31d17] border-[#cc241d]/30',
  failed: 'bg-[#cc241d]/12 text-[#a31d17] border-[#cc241d]/30',
  urgent: 'bg-[#cc241d]/12 text-[#a31d17] border-[#cc241d]/30',
  high: 'bg-[#ff7a3a]/18 text-[#b5410e] border-[#d95314]/30',
  medium: 'bg-[#d79921]/15 text-[#8a5d00] border-[#d79921]/35',
  low: 'bg-[#1a1714]/8 text-[#5a5148] border-[#1a1714]/15',
  inferred: 'bg-[#b16286]/14 text-[#7d3c5a] border-[#b16286]/30',
  manual_entry: 'bg-[#1a1714]/8 text-[#2e2a27] border-[#1a1714]/20',
  seeded_demo: 'bg-[#b16286]/14 text-[#7d3c5a] border-[#b16286]/30',
  openai_structured: 'bg-[#458588]/15 text-[#2d5d5f] border-[#458588]/30',
}

export function StatusBadge({
  value,
  label,
  className = '',
}: {
  value: string
  label?: string
  className?: string
}) {
  const style =
    STATUS_STYLES[value.toLowerCase()] ||
    'bg-[#1a1714]/8 text-[#2e2a27] border-[#1a1714]/15'
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-medium whitespace-nowrap ${style} ${className}`}
    >
      {label || humanizeLabel(value)}
    </span>
  )
}
