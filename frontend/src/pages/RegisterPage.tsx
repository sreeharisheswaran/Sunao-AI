import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { ErrorBanner } from '../components/ErrorBanner'
import { SunaoMark } from '../components/SunaoMark'

export function RegisterPage() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({
    organization_name: '',
    industry: 'fmcg',
    full_name: '',
    email: '',
    phone: '',
    password: '',
    preferred_language: 'hinglish' as 'english' | 'hindi' | 'hinglish',
  })
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await register({
        organization_name: form.organization_name,
        industry: form.industry,
        full_name: form.full_name,
        email: form.email,
        phone: form.phone || undefined,
        password: form.password,
        preferred_language: form.preferred_language,
      })
      navigate('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to create workspace.')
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

      <div className="relative w-full max-w-lg sunao-window p-7 sm:p-9 bg-[#fffdf8]">
        <Link to="/welcome" className="inline-flex items-center gap-2.5 text-[#1a1714]">
          <SunaoMark className="h-7 w-7" color="#1a1714" />
          <span className="font-display text-[26px] font-bold tracking-[-0.01em] leading-none">
            sunao
          </span>
        </Link>

        <div className="mt-5 space-y-1">
          <p className="sunao-kicker">Create workspace</p>
          <h1 className="font-display text-[32px] font-semibold leading-[1.1] tracking-[-0.02em] text-[#1a1714]">
            Start <em>listening</em> to the field.
          </h1>
          <p className="text-[14px] text-[#5a5148]">
            Isolated multi-tenant workspace with team roles and audit trail.
          </p>
        </div>

        {error && (
          <div className="mt-4">
            <ErrorBanner message={error} onDismiss={() => setError(null)} />
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-5 space-y-3.5">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="text-xs font-semibold text-[#2e2a27] uppercase tracking-wide">
                Organization Name
              </label>
              <input
                type="text"
                required
                value={form.organization_name}
                onChange={(e) => setForm({ ...form, organization_name: e.target.value })}
                placeholder="Apex FMCG Pvt Ltd"
                className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.2)] bg-[#f7f3ec]/60 px-3 py-2 text-sm focus:border-[#d95314] focus:bg-[#fffdf8] focus:outline-none"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-[#2e2a27] uppercase tracking-wide">
                Industry
              </label>
              <select
                value={form.industry}
                onChange={(e) => setForm({ ...form, industry: e.target.value })}
                className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.2)] bg-[#f7f3ec]/60 px-3 py-2 text-sm focus:border-[#d95314] focus:bg-[#fffdf8] focus:outline-none"
              >
                <option value="fmcg">FMCG / Retail Distribution</option>
                <option value="pharma">Pharmaceuticals</option>
                <option value="insurance">Insurance Surveying</option>
                <option value="services">Field Services</option>
              </select>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="text-xs font-semibold text-[#2e2a27] uppercase tracking-wide">
                Your Full Name
              </label>
              <input
                type="text"
                required
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                placeholder="Priya Mehta"
                className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.2)] bg-[#f7f3ec]/60 px-3 py-2 text-sm focus:border-[#d95314] focus:bg-[#fffdf8] focus:outline-none"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-[#2e2a27] uppercase tracking-wide">
                Preferred Language
              </label>
              <select
                value={form.preferred_language}
                onChange={(e) =>
                  setForm({
                    ...form,
                    preferred_language: e.target.value as 'english' | 'hindi' | 'hinglish',
                  })
                }
                className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.2)] bg-[#f7f3ec]/60 px-3 py-2 text-sm focus:border-[#d95314] focus:bg-[#fffdf8] focus:outline-none"
              >
                <option value="hinglish">Hinglish (Recommended)</option>
                <option value="english">English</option>
                <option value="hindi">Hindi</option>
              </select>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="text-xs font-semibold text-[#2e2a27] uppercase tracking-wide">
                Work Email
              </label>
              <input
                type="email"
                required
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="admin@company.com"
                className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.2)] bg-[#f7f3ec]/60 px-3 py-2 text-sm focus:border-[#d95314] focus:bg-[#fffdf8] focus:outline-none"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-[#2e2a27] uppercase tracking-wide">
                Phone (optional)
              </label>
              <input
                type="text"
                value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
                placeholder="+91-98xxxxxxxx"
                className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.2)] bg-[#f7f3ec]/60 px-3 py-2 text-sm focus:border-[#d95314] focus:bg-[#fffdf8] focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="text-xs font-semibold text-[#2e2a27] uppercase tracking-wide">
              Password (min 8 chars)
            </label>
            <input
              type="password"
              required
              minLength={8}
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              placeholder="Create strong password"
              className="mt-1 w-full rounded-[12px] border border-[rgba(26,23,20,0.2)] bg-[#f7f3ec]/60 px-3 py-2 text-sm focus:border-[#d95314] focus:bg-[#fffdf8] focus:outline-none"
            />
          </div>

          <button type="submit" disabled={submitting} className="sunao-btn-dark w-full !py-3 mt-1">
            {submitting ? 'Creating workspace...' : 'Create workspace'}
          </button>
        </form>

        <p className="mt-5 text-center text-sm text-[#5a5148]">
          Already have an account?{' '}
          <Link to="/login" className="font-semibold text-[#d95314] underline underline-offset-4">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  )
}
