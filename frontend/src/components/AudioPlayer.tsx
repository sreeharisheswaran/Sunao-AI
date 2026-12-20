import { useEffect, useState } from 'react'
import { Download, Loader2, Volume2 } from 'lucide-react'
import { fetchAuthorizedBlobUrl } from '../lib/api'
import { formatBytes, formatDuration } from '../lib/format'
import type { AudioRecording } from '../types'

export function AudioPlayer({
  visitId,
  recording,
}: {
  visitId: string
  recording: AudioRecording
}) {
  const [blobUrl, setBlobUrl] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let url: string | null = null
    let mounted = true
    setLoading(true)
    setError(null)
    fetchAuthorizedBlobUrl(`/visits/${visitId}/audio/${recording.id}`)
      .then((created) => {
        if (!mounted) {
          URL.revokeObjectURL(created)
          return
        }
        url = created
        setBlobUrl(created)
      })
      .catch((err) => {
        if (mounted) setError(err instanceof Error ? err.message : 'Unable to load audio.')
      })
      .finally(() => {
        if (mounted) setLoading(false)
      })

    return () => {
      mounted = false
      if (url) URL.revokeObjectURL(url)
    }
  }, [visitId, recording.id])

  return (
    <div className="rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#f7f3ec] p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#5a5148]">
        <div className="flex items-center gap-2 font-mono font-medium text-[#1a1714]">
          <Volume2 className="h-4 w-4 text-[#d95314]" />
          <span className="truncate max-w-[220px]">{recording.original_filename}</span>
        </div>
        <div className="flex items-center gap-3 font-mono">
          <span>{formatBytes(recording.file_size_bytes)}</span>
          {recording.duration_seconds !== null && (
            <span>{formatDuration(recording.duration_seconds)}</span>
          )}
          {blobUrl && (
            <a
              href={blobUrl}
              download={recording.original_filename}
              className="inline-flex items-center gap-1 font-sans font-semibold text-[#d95314] hover:underline"
            >
              <Download className="h-3.5 w-3.5" /> Save
            </a>
          )}
        </div>
      </div>

      <div className="mt-2.5">
        {loading && (
          <div className="flex items-center gap-2 text-xs text-[#5a5148]">
            <Loader2 className="h-3.5 w-3.5 animate-spin text-[#d95314]" /> Loading audio securely...
          </div>
        )}
        {error && <p className="text-xs text-[#cc241d]">{error}</p>}
        {blobUrl && !loading && (
          <audio controls src={blobUrl} className="w-full h-10" preload="metadata" />
        )}
      </div>
    </div>
  )
}
