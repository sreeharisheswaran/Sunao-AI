import type { LucideIcon } from 'lucide-react'

const TONE_MAP = {
  navy: 'bg-[#1a1714] text-[#ff7a3a]',
  blue: 'bg-[#458588]/15 text-[#2d5d5f]',
  green: 'bg-[#689d6a]/15 text-[#427b58]',
  amber: 'bg-[#d79921]/15 text-[#8a5d00]',
  red: 'bg-[#cc241d]/12 text-[#a31d17]',
}

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  tone = 'navy',
}: {
  label: string
  value: number | string
  hint?: string
  icon: LucideIcon
  tone?: keyof typeof TONE_MAP
}) {
  return (
    <div className="sunao-card p-4 sm:p-5 transition-shadow hover:shadow-md">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-semibold tracking-[0.08em] text-[#5a5148] uppercase">
            {label}
          </p>
          <p className="mt-1.5 font-display text-[30px] sm:text-[34px] font-semibold leading-none tracking-[-0.02em] text-[#1a1714]">
            {value}
          </p>
          {hint && <p className="mt-1.5 text-[12px] text-[#5a5148]">{hint}</p>}
        </div>
        <div
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-[12px] ${TONE_MAP[tone]}`}
        >
          <Icon className="h-5 w-5" />
        </div>
      </div>
    </div>
  )
}
