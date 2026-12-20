import { AlertCircle, X } from 'lucide-react'

export function ErrorBanner({
  message,
  onDismiss,
}: {
  message: string
  onDismiss?: () => void
}) {
  return (
    <div
      role="alert"
      className="flex items-start gap-3 rounded-[12px] border border-[#cc241d]/30 bg-[#fdf0ee] px-4 py-3 text-sm text-[#7f1a16]"
    >
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#cc241d]" />
      <div className="flex-1">{message}</div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="text-[#cc241d]/70 hover:text-[#cc241d]"
          aria-label="Dismiss error"
        >
          <X className="h-4 w-4" />
        </button>
      )}
    </div>
  )
}
