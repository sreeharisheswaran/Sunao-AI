import { Loader2 } from 'lucide-react'

export function LoadingState({ label = 'Loading...' }: { label?: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-16 text-[#5a5148]">
      <Loader2 className="h-7 w-7 animate-spin text-[#d95314]" />
      <p className="mt-3 text-sm font-medium">{label}</p>
    </div>
  )
}
