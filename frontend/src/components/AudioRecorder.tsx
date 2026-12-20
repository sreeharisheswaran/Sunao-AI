import { useEffect, useRef, useState } from 'react'
import { Mic, Pause, Play, RotateCcw, Square, Upload, AlertCircle, CheckCircle2 } from 'lucide-react'
import { formatBytes, formatDuration } from '../lib/format'

export interface CapturedAudio {
  blob: Blob
  filename: string
  mimeType: string
  durationSeconds: number
  source: 'voice_note' | 'audio_upload'
  recordingStartedAt?: string | null
  recordingCompletedAt?: string | null
}

const MAX_MB = 25
const ACCEPTED_TYPES = '.webm,.wav,.mp3,.m4a,.mp4,.ogg,.opus,.flac,.aac'

function pickSupportedMime(): { mimeType: string; ext: string } {
  const candidates = [
    { mimeType: 'audio/webm;codecs=opus', ext: 'webm' },
    { mimeType: 'audio/webm', ext: 'webm' },
    { mimeType: 'audio/mp4', ext: 'm4a' },
    { mimeType: 'audio/ogg;codecs=opus', ext: 'ogg' },
  ]
  if (typeof MediaRecorder !== 'undefined' && typeof MediaRecorder.isTypeSupported === 'function') {
    for (const c of candidates) {
      if (MediaRecorder.isTypeSupported(c.mimeType)) return c
    }
  }
  return { mimeType: 'audio/webm', ext: 'webm' }
}

export function AudioRecorder({
  onAudioReady,
  onClear,
  disabled = false,
}: {
  onAudioReady: (audio: CapturedAudio) => void
  onClear: () => void
  disabled?: boolean
}) {
  const [state, setState] = useState<'idle' | 'recording' | 'paused' | 'ready'>('idle')
  const [seconds, setSeconds] = useState(0)
  const [levels, setLevels] = useState<number[]>(() => Array(20).fill(0.12))
  const [error, setError] = useState<string | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [capturedMeta, setCapturedMeta] = useState<CapturedAudio | null>(null)

  const mediaRecorderRef = useRef<MediaRecorder | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const chunksRef = useRef<BlobPart[]>([])
  const timerRef = useRef<number | null>(null)
  const audioCtxRef = useRef<AudioContext | null>(null)
  const rafRef = useRef<number | null>(null)
  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const durationRef = useRef(0)
  const startedAtRef = useRef<string | null>(null)

  const cleanupMedia = () => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current)
      timerRef.current = null
    }
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current)
      rafRef.current = null
    }
    if (audioCtxRef.current) {
      void audioCtxRef.current.close()
      audioCtxRef.current = null
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop())
      streamRef.current = null
    }
  }

  useEffect(() => {
    return () => {
      cleanupMedia()
      if (previewUrl) URL.revokeObjectURL(previewUrl)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const startMeter = (stream: MediaStream) => {
    try {
      const ctx = new AudioContext()
      audioCtxRef.current = ctx
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 64
      const src = ctx.createMediaStreamSource(stream)
      src.connect(analyser)
      const data = new Uint8Array(analyser.frequencyBinCount)

      const tick = () => {
        analyser.getByteFrequencyData(data)
        const bars = Array.from({ length: 20 }, (_, i) => {
          const val = data[i % data.length] / 255
          return Math.max(0.1, Math.min(1, val * 1.15))
        })
        setLevels(bars)
        rafRef.current = requestAnimationFrame(tick)
      }
      tick()
    } catch {
      // Visualizer optional
    }
  }

  const startRecording = async () => {
    setError(null)
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setError(
        'In-browser audio recording is unavailable in this browser. Please upload an audio file instead.'
      )
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      })
      streamRef.current = stream
      const { mimeType, ext } = pickSupportedMime()
      const recorder = MediaRecorder.isTypeSupported(mimeType)
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream)

      chunksRef.current = []
      durationRef.current = 0
      setSeconds(0)

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data)
      }
      recorder.onstop = () => {
        const finalType = recorder.mimeType || mimeType
        const blob = new Blob(chunksRef.current, { type: finalType })
        if (blob.size === 0) {
          setError('No audio was captured. Please try speaking again closer to the microphone.')
          setState('idle')
          cleanupMedia()
          return
        }
        const url = URL.createObjectURL(blob)
        if (previewUrl) URL.revokeObjectURL(previewUrl)
        setPreviewUrl(url)
        const captured: CapturedAudio = {
          blob,
          filename: `visit_note_${new Date().toISOString().replace(/[:.]/g, '-')}.${ext}`,
          mimeType: finalType,
          durationSeconds: durationRef.current,
          source: 'voice_note',
          recordingStartedAt: startedAtRef.current,
          recordingCompletedAt: new Date().toISOString(),
        }
        setCapturedMeta(captured)
        setState('ready')
        onAudioReady(captured)
        cleanupMedia()
      }

      mediaRecorderRef.current = recorder
      startedAtRef.current = new Date().toISOString()
      recorder.start(250)
      setState('recording')
      startMeter(stream)

      timerRef.current = window.setInterval(() => {
        durationRef.current += 1
        setSeconds(durationRef.current)
      }, 1000)
    } catch (err) {
      cleanupMedia()
      const name = err instanceof DOMException ? err.name : ''
      if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
        setError(
          'Microphone permission was denied. Please allow microphone access in your browser site settings and try again, or upload an existing audio file.'
        )
      } else if (name === 'NotFoundError') {
        setError('No microphone device was found. You can upload an existing audio file below.')
      } else {
        setError('Could not start microphone recording. Check device permissions or upload a file.')
      }
    }
  }

  const pauseRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state === 'recording') {
      mediaRecorderRef.current.pause()
      if (timerRef.current) {
        window.clearInterval(timerRef.current)
        timerRef.current = null
      }
      setLevels(Array(20).fill(0.12))
      setState('paused')
    }
  }

  const resumeRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state === 'paused') {
      mediaRecorderRef.current.resume()
      timerRef.current = window.setInterval(() => {
        durationRef.current += 1
        setSeconds(durationRef.current)
      }, 1000)
      setState('recording')
    }
  }

  const stopRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop()
    }
  }

  const resetRecording = () => {
    cleanupMedia()
    if (previewUrl) URL.revokeObjectURL(previewUrl)
    setPreviewUrl(null)
    setCapturedMeta(null)
    setSeconds(0)
    durationRef.current = 0
    setError(null)
    setState('idle')
    onClear()
  }

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setError(null)
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    if (file.size === 0) {
      setError('Selected file is empty.')
      return
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      setError(`Audio file exceeds ${MAX_MB} MB limit.`)
      return
    }
    const url = URL.createObjectURL(file)
    if (previewUrl) URL.revokeObjectURL(previewUrl)
    setPreviewUrl(url)
    const captured: CapturedAudio = {
      blob: file,
      filename: file.name,
      mimeType: file.type || 'audio/mpeg',
      durationSeconds: 0,
      source: 'audio_upload',
    }
    setCapturedMeta(captured)
    setState('ready')
    onAudioReady(captured)
  }

  return (
    <div className="space-y-4">
      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-[12px] border border-[#cc241d]/30 bg-[#fdf0ee] px-4 py-3 text-sm text-[#7f1a16]"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#cc241d]" />
          <span>{error}</span>
        </div>
      )}

      <div className="sunao-window">
        <div className="flex items-center justify-between border-b border-[rgba(26,23,20,0.1)] bg-[#ebe5da] px-4 py-2">
          <div className="flex items-center gap-1.5" aria-hidden="true">
            <span className="h-2.5 w-2.5 rounded-full bg-[#ff5f57]" />
            <span className="h-2.5 w-2.5 rounded-full bg-[#febc2e]" />
            <span className="h-2.5 w-2.5 rounded-full bg-[#28c840]" />
          </div>
          <span className="text-[12px] font-medium text-[#5a5148]">sunao_recorder</span>
          <span className="w-8" />
        </div>

        <div className="flex flex-col items-center bg-[#fffdf8] px-4 py-9 text-center sm:px-8">
          <div
            className={`mb-5 inline-flex items-center gap-2 rounded-full px-3.5 py-1 text-[12px] font-semibold ${
              state === 'recording'
                ? 'bg-[#cc241d]/12 text-[#a31d17]'
                : state === 'paused'
                  ? 'bg-[#d79921]/18 text-[#8a5d00]'
                  : state === 'ready'
                    ? 'bg-[#689d6a]/15 text-[#427b58]'
                    : 'bg-[#f7f3ec] text-[#5a5148]'
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                state === 'recording'
                  ? 'bg-[#cc241d] animate-pulse'
                  : state === 'paused'
                    ? 'bg-[#d79921]'
                    : state === 'ready'
                      ? 'bg-[#427b58]'
                      : 'bg-[#5a5148]/50'
              }`}
            />
            {state === 'idle' && 'Ready to record'}
            {state === 'recording' && 'Listening — speak naturally'}
            {state === 'paused' && 'Recording paused'}
            {state === 'ready' && 'Audio ready for submission'}
          </div>

          <div className="font-mono text-4xl font-medium tracking-tight text-[#1a1714] sm:text-5xl">
            {formatDuration(seconds)}
          </div>

          {state !== 'ready' && (
            <div className="mt-5 flex h-12 items-center justify-center gap-1" aria-hidden="true">
              {levels.map((lvl, idx) => (
                <div
                  key={idx}
                  className={`w-1.5 rounded-full transition-all duration-100 ${
                    state === 'recording' ? 'bg-[#ff7a3a]' : 'bg-[rgba(26,23,20,0.14)]'
                  }`}
                  style={{ height: `${Math.round(lvl * 44)}px` }}
                />
              ))}
            </div>
          )}

          <div className="mt-6 flex flex-wrap items-center justify-center gap-4">
            {state === 'idle' && (
              <button
                type="button"
                disabled={disabled}
                onClick={() => void startRecording()}
                className="flex h-24 w-24 items-center justify-center rounded-full bg-[#1a1714] text-[#ff7a3a] shadow-[0_12px_28px_rgba(26,23,20,0.28)] transition hover:scale-105 hover:bg-[#2b2621] active:scale-95 disabled:opacity-50"
                aria-label="Start recording"
              >
                <Mic className="h-10 w-10" />
              </button>
            )}

            {state === 'recording' && (
              <>
                <button
                  type="button"
                  onClick={pauseRecording}
                  className="flex h-14 w-14 items-center justify-center rounded-full border border-[rgba(26,23,20,0.2)] bg-[#f7f3ec] text-[#1a1714] hover:bg-[#ebe5da]"
                  aria-label="Pause recording"
                >
                  <Pause className="h-6 w-6" />
                </button>
                <div className="relative">
                  <span className="animate-recording-ring absolute inset-0 rounded-full bg-[#ff7a3a]/45" />
                  <button
                    type="button"
                    onClick={stopRecording}
                    className="relative flex h-20 w-20 items-center justify-center rounded-full bg-[#cc241d] text-[#fffdf8] shadow-lg"
                    aria-label="Stop recording"
                  >
                    <Square className="h-7 w-7 fill-white" />
                  </button>
                </div>
              </>
            )}

            {state === 'paused' && (
              <>
                <button
                  type="button"
                  onClick={resumeRecording}
                  className="flex h-14 w-14 items-center justify-center rounded-full bg-[#1a1714] text-[#ff7a3a] shadow-sm"
                  aria-label="Resume recording"
                >
                  <Play className="h-6 w-6 ml-0.5" />
                </button>
                <button
                  type="button"
                  onClick={stopRecording}
                  className="flex h-16 w-16 items-center justify-center rounded-full bg-[#cc241d] text-[#fffdf8] shadow-md"
                  aria-label="Stop recording"
                >
                  <Square className="h-6 w-6 fill-white" />
                </button>
                <button
                  type="button"
                  onClick={resetRecording}
                  className="flex h-14 w-14 items-center justify-center rounded-full border border-[rgba(26,23,20,0.2)] bg-[#f7f3ec] text-[#1a1714]"
                  aria-label="Discard and re-record"
                >
                  <RotateCcw className="h-5 w-5" />
                </button>
              </>
            )}
          </div>

          {state === 'idle' && (
            <p className="mt-5 max-w-md text-[13px] text-[#5a5148]">
              Tap the mic and speak in <strong>Hindi, English, or Hinglish</strong>. Example:
              “Aaj Sharma General Store visit kiya, 20 cartons ka order confirm hua...”
            </p>
          )}

          {state === 'ready' && previewUrl && capturedMeta && (
            <div className="mt-6 w-full max-w-lg space-y-3 rounded-[12px] border border-[#689d6a]/35 bg-[#689d6a]/8 p-4 text-left">
              <div className="flex items-center justify-between gap-2 text-xs text-[#427b58]">
                <span className="inline-flex items-center gap-1.5 font-semibold">
                  <CheckCircle2 className="h-4 w-4" />
                  <span className="truncate max-w-[240px] font-mono">{capturedMeta.filename}</span>
                </span>
                <span className="font-mono">{formatBytes(capturedMeta.blob.size)}</span>
              </div>
              <audio controls src={previewUrl} className="w-full h-10" />
              <div className="flex justify-end">
                <button
                  type="button"
                  onClick={resetRecording}
                  className="sunao-btn-ghost !py-1.5 !px-3 !text-xs"
                >
                  <RotateCcw className="h-3.5 w-3.5" /> Re-record / Replace
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {state === 'idle' && (
        <div className="flex flex-col items-center justify-between gap-3 rounded-[12px] border border-dashed border-[rgba(26,23,20,0.28)] bg-[#fffdf8] px-4 py-4 sm:flex-row">
          <div className="text-center sm:text-left">
            <p className="text-sm font-semibold text-[#1a1714]">Or upload an existing recording</p>
            <p className="font-mono text-[11px] text-[#5a5148] mt-0.5">
              .webm .wav .mp3 .m4a .ogg .flac .aac (max {MAX_MB} MB)
            </p>
          </div>
          <input
            ref={fileInputRef}
            type="file"
            accept={ACCEPTED_TYPES}
            onChange={handleFileChange}
            className="hidden"
          />
          <button
            type="button"
            disabled={disabled}
            onClick={() => fileInputRef.current?.click()}
            className="sunao-btn-ghost !py-2 !px-4 !text-sm"
          >
            <Upload className="h-4 w-4 text-[#d95314]" /> Choose Audio File
          </button>
        </div>
      )}
    </div>
  )
}
