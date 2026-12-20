import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { MapPin, Phone, Plus, Search, Store, X } from 'lucide-react'
import { apiRequest } from '../lib/api'
import { humanizeLabel } from '../lib/format'
import type { Customer } from '../types'
import { ErrorBanner } from '../components/ErrorBanner'
import { LoadingState } from '../components/LoadingState'
import { StatusBadge } from '../components/StatusBadge'

export function CustomersPage() {
  const [customers, setCustomers] = useState<Customer[]>([])
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [showAdd, setShowAdd] = useState(false)
  const [form, setForm] = useState({
    name: '',
    customer_type: 'retail_shop',
    contact_person: '',
    phone: '',
    email: '',
    city: '',
    address: '',
  })

  const load = (q = '') => {
    setLoading(true)
    const params = q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ''
    apiRequest<Customer[]>(`/customers${params}`)
      .then(setCustomers)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load customers.'))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load(query)
  }, [query])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      await apiRequest('/customers', { method: 'POST', body: form })
      setShowAdd(false)
      setForm({
        name: '',
        customer_type: 'retail_shop',
        contact_person: '',
        phone: '',
        email: '',
        city: '',
        address: '',
      })
      load(query)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create customer.')
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-display font-semibold tracking-tight text-[#1a1714]">Customers & Sites</h1>
          <p className="text-sm text-[#5a5148]">
            Retail shops, clinics, pharmacies, and inspection sites linked to visit reports.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowAdd(true)}
          className="inline-flex items-center gap-2 rounded-[12px] bg-[#1a1714] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#1a1714]"
        >
          <Plus className="h-4 w-4" /> Add Customer
        </button>
      </div>

      <div className="relative max-w-md">
        <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-[#5a5148]/75" />
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search shop, doctor, contact, or city..."
          className="w-full rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] py-2 pr-3 pl-9 text-sm focus:border-[#d95314] focus:outline-none"
        />
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}

      {loading ? (
        <LoadingState label="Loading customers..." />
      ) : customers.length === 0 ? (
        <div className="rounded-[14px] border border-dashed border-[rgba(26,23,20,0.22)] bg-[#fffdf8] py-12 text-center text-sm text-[#5a5148]">
          No customers found. Add your first customer or let voice-note confirmation create one.
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {customers.map((c) => (
            <Link
              key={c.id}
              to={`/customers/${c.id}`}
              className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-5 transition hover:border-[#d95314]/45 hover:shadow-sm"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5 min-w-0">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[12px] bg-[#ff7a3a]/12 text-[#d95314]">
                    <Store className="h-5 w-5" />
                  </div>
                  <div className="min-w-0">
                    <p className="truncate font-bold text-[#1a1714]">{c.name}</p>
                    <p className="text-xs text-[#5a5148]">{humanizeLabel(c.customer_type)}</p>
                  </div>
                </div>
              </div>
              <div className="mt-4 space-y-1 text-xs text-[#5a5148]">
                {c.city && (
                  <p className="flex items-center gap-1.5">
                    <MapPin className="h-3.5 w-3.5 text-[#5a5148]/75" /> {c.city}
                  </p>
                )}
                {c.phone && (
                  <p className="flex items-center gap-1.5">
                    <Phone className="h-3.5 w-3.5 text-[#5a5148]/75" /> {c.phone}
                  </p>
                )}
              </div>
              <div className="mt-4 flex items-center justify-between border-t border-[rgba(26,23,20,0.09)] pt-3 text-xs">
                <span className="font-semibold text-[#2e2a27]">{c.visit_count} visit(s)</span>
                {c.open_commitments_count > 0 ? (
                  <StatusBadge value="pending" label={`${c.open_commitments_count} open`} />
                ) : (
                  <span className="text-[#427b58] font-medium">Clear</span>
                )}
              </div>
            </Link>
          ))}
        </div>
      )}

      {showAdd && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-[14px] bg-[#fffdf8] p-6 shadow-xl space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-[#1a1714]">Add Customer / Site</h2>
              <button
                type="button"
                onClick={() => setShowAdd(false)}
                className="text-[#5a5148]/75 hover:text-[#5a5148]"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3">
              <input
                type="text"
                required
                placeholder="Customer / Shop Name"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full rounded-[12px] border border-[rgba(26,23,20,0.22)] px-3 py-2 text-sm"
              />
              <select
                value={form.customer_type}
                onChange={(e) => setForm({ ...form, customer_type: e.target.value })}
                className="w-full rounded-[12px] border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-3 py-2 text-sm"
              >
                <option value="retail_shop">Retail Shop</option>
                <option value="pharmacy">Pharmacy</option>
                <option value="doctor">Doctor / Clinic</option>
                <option value="insurance_site">Insurance Site</option>
                <option value="corporate">Corporate</option>
              </select>
              <div className="grid grid-cols-2 gap-3">
                <input
                  type="text"
                  placeholder="Contact Person"
                  value={form.contact_person}
                  onChange={(e) => setForm({ ...form, contact_person: e.target.value })}
                  className="rounded-[12px] border border-[rgba(26,23,20,0.22)] px-3 py-2 text-sm"
                />
                <input
                  type="text"
                  placeholder="Phone"
                  value={form.phone}
                  onChange={(e) => setForm({ ...form, phone: e.target.value })}
                  className="rounded-[12px] border border-[rgba(26,23,20,0.22)] px-3 py-2 text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <input
                  type="email"
                  placeholder="Email"
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  className="rounded-[12px] border border-[rgba(26,23,20,0.22)] px-3 py-2 text-sm"
                />
                <input
                  type="text"
                  placeholder="City"
                  value={form.city}
                  onChange={(e) => setForm({ ...form, city: e.target.value })}
                  className="rounded-[12px] border border-[rgba(26,23,20,0.22)] px-3 py-2 text-sm"
                />
              </div>
              <input
                type="text"
                placeholder="Street Address"
                value={form.address}
                onChange={(e) => setForm({ ...form, address: e.target.value })}
                className="w-full rounded-[12px] border border-[rgba(26,23,20,0.22)] px-3 py-2 text-sm"
              />
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAdd(false)}
                  className="rounded-[12px] border border-[rgba(26,23,20,0.15)] px-4 py-2 text-sm font-medium"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-[12px] bg-[#1a1714] px-4 py-2 text-sm font-semibold text-white hover:bg-[#1a1714]"
                >
                  Save Customer
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
