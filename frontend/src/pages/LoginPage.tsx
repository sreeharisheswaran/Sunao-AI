import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ShieldCheck } from 'lucide-react'
import { useAuth } from '../lib/auth'
import { ErrorBanner } from '../components/ErrorBanner'
import { SunaoMark } from '../components/SunaoMark'

export function LoginPage() {
  const { login, enterDemo, aiStatus } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [demoLoading, setDemoLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleEnterDemo = async (role: 'manager' | 'field_executive') => {
    setError(null)
    setDemoLoading(true)
    try {
      await enterDemo(role)
      navigate(role === 'manager' ? '/summary' : '/')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to start demo mode.')
    } finally {
      setDemoLoading(false)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await login(email.trim(), password)
      navigate('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="sunao-hero-bg relative min-h-screen overflow-hidden flex items-center justify-center p-4">
      <span
        aria-hidden="true"
        className="pointer-events-none select-none font-display font-bold text-[#1a1714]/[0.09] absolute -bottom-8 -right-6 text-[clamp(120px,22vw,260px)] leading-none"
      >
        सुनाओ
      </span>

      <div className="relative w-full max-w-md sunao-window p-7 sm:p-9 bg-[#fffdf8]">
        <Link to="/welcome" className="inline-flex items-center gap-2.5 text-[#1a1714]">
          <SunaoMark className="h-7 w-7" color="#1a1714" />
          <span className="font-display text-[26px] font-bold tracking-[-0.01em] leading-none">
            sunao
          </span>
        </Link>

        <div className="mt-6 space-y-1.5">
          <p className="sunao-kicker">sunao.ai · workspace</p>
          <h1 className="font-display text-[32px] font-semibold leading-[1.1] tracking-[-0.02em] text-[#1a1714]">
            Welcome <em>back.</em>
          </h1>
          <p className="text-[14px] text-[#5a5148]">
            Speak your visits in Hindi, English, or Hinglish and track every promise.
          </p>
        </div>

        {error && (
          <div className="mt-4">
            <ErrorBanner message={error} onDismiss={() => setError(null)} />
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label htmlFor="email" className="text-xs font-semibold text-[#2e2a27] uppercase tracking-wide">
              Work Email
            </label>
            <input
              id="email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.com"
              className="mt-1.5 w-full rounded-[12px] border border-[rgba(26,23,20,0.2)] bg-[#f7f3ec]/60 px-3.5 py-2.5 text-sm text-[#1a1714] focus:border-[#d95314] focus:bg-[#fffdf8] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="password" className="text-xs font-semibold text-[#2e2a27] uppercase tracking-wide">
              Password
            </label>
            <input
              id="password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="mt-1.5 w-full rounded-[12px] border border-[rgba(26,23,20,0.2)] bg-[#f7f3ec]/60 px-3.5 py-2.5 text-sm text-[#1a1714] focus:border-[#d95314] focus:bg-[#fffdf8] focus:outline-none"
            />
          </div>

          <button type="submit" disabled={submitting} className="sunao-btn-dark w-full !py-3">
            {submitting ? 'Signing in...' : 'Sign in to Sunao'}
          </button>
        </form>

        {aiStatus?.demo_seed_hints && (
          <div className="mt-5 rounded-[12px] border border-[#d95314]/25 bg-[#f7f3ec] p-3.5 text-xs text-[#2e2a27]">
            <p className="flex items-center gap-1.5 font-semibold text-[#d95314]">
              <ShieldCheck className="h-3.5 w-3.5" /> Local Demo Accounts (seeded)
            </p>
            <div className="mt-1.5 grid gap-1 font-mono text-[11px]">
              <span>Executive: ravi@fieldvoice.demo</span>
              <span>Manager: manager@fieldvoice.demo</span>
              <span>Admin: admin@fieldvoice.demo</span>
            </div>
          </div>
        )}

        <div className="mt-6 rounded-[12px] border border-[rgba(26,23,20,0.14)] bg-[#f7f3ec] p-4 space-y-2.5">
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#d95314]">
            Try Hackathon Demo Sandbox
          </p>
          <p className="text-xs text-[#5a5148]">
            Isolated demo workspace with 5 employees, 22 customers, orders, overdue payments & AI insights.
          </p>
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              disabled={demoLoading}
              onClick={() => void handleEnterDemo('manager')}
              className="sunao-btn-dark !py-2 !px-3 !text-xs"
            >
              Demo Manager
            </button>
            <button
              type="button"
              disabled={demoLoading}
              onClick={() => void handleEnterDemo('field_executive')}
              className="sunao-btn-ghost !py-2 !px-3 !text-xs"
            >
              Demo Executive
            </button>
          </div>
        </div>

        <p className="mt-5 text-center text-sm text-[#5a5148]">
          New organization?{' '}
          <Link to="/register" className="font-semibold text-[#d95314] underline underline-offset-4">
            Create workspace
          </Link>
        </p>
      </div>
    </div>
  )
}
