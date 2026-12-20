import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { PipelineStepper } from '../components/PipelineStepper'
import { StatusBadge } from '../components/StatusBadge'
import { AudioRecorder } from '../components/AudioRecorder'
import { LandingPage } from '../pages/LandingPage'
import { AuthProvider } from '../lib/auth'
import { formatBytes, formatDuration } from '../lib/format'

describe('Sunao UI Components & Formatters', () => {
  it('formats durations and byte sizes accurately', () => {
    expect(formatDuration(0)).toBe('00:00')
    expect(formatDuration(125)).toBe('02:05')
    expect(formatBytes(512)).toBe('512 B')
    expect(formatBytes(2048)).toBe('2.0 KB')
  })

  it('renders StatusBadge labels cleanly', () => {
    render(<StatusBadge value="needs_review" />)
    expect(screen.getByText('Needs Review')).toBeInTheDocument()
  })

  it('renders PipelineStepper stages', () => {
    render(
      <MemoryRouter>
        <PipelineStepper visitStatus="needs_review" />
      </MemoryRouter>
    )
    expect(screen.getByText('Uploaded')).toBeInTheDocument()
    expect(screen.getByText('Transcribing')).toBeInTheDocument()
    expect(screen.getByText('AI Report')).toBeInTheDocument()
    expect(screen.getByText('Review')).toBeInTheDocument()
    expect(screen.getByText('Saved')).toBeInTheDocument()
  })

  it('renders AudioRecorder start button and upload fallback', () => {
    const onReady = vi.fn()
    const onClear = vi.fn()
    render(<AudioRecorder onAudioReady={onReady} onClear={onClear} />)
    expect(screen.getByRole('button', { name: 'Start recording' })).toBeInTheDocument()
    expect(screen.getByText(/Choose Audio File/i)).toBeInTheDocument()
  })

  it('renders Kaho-styled Sunao landing page with interactive schema and workflow tabs', () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          ai_configured: false,
          stt_configured: false,
          llm_configured: false,
        }),
      })
    )

    render(
      <AuthProvider>
        <MemoryRouter>
          <LandingPage />
        </MemoryRouter>
      </AuthProvider>
    )

    expect(screen.getAllByText('sunao.ai').length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText('सुनाओ').length).toBeGreaterThanOrEqual(2)

    // Interactive JSON schema tab switch
    fireEvent.click(screen.getByRole('button', { name: /Commitments/i }))
    expect(screen.getByText('"amount_or_quantity"')).toBeInTheDocument()

    // Interactive dark shelf workflow tab switch
    fireEvent.click(screen.getByRole('button', { name: 'Pharma Reps' }))
    expect(screen.getAllByText('Dr. Meera Nair').length).toBeGreaterThanOrEqual(1)
  })
})
