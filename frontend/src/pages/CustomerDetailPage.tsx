import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Mail, MapPin, Phone } from 'lucide-react'
import { apiRequest } from '../lib/api'
import { formatDate, humanizeLabel } from '../lib/format'
import type { CommitmentRecord, Customer, VisitListItem } from '../types'
import { ErrorBanner } from '../components/ErrorBanner'
import { LoadingState } from '../components/LoadingState'
import { StatusBadge } from '../components/StatusBadge'

export function CustomerDetailPage() {
  const { id } = useParams<{ id: string }>()
  const [customer, setCustomer] = useState<Customer | null>(null)
  const [visits, setVisits] = useState<VisitListItem[]>([])
  const [commitments, setCommitments] = useState<CommitmentRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!id) return
    Promise.all([
      apiRequest<Customer>(`/customers/${id}`),
      apiRequest<VisitListItem[]>(`/visits?customer_id=${id}`),
      apiRequest<CommitmentRecord[]>(`/commitments?customer_id=${id}`),
    ])
      .then(([c, v, cm]) => {
        setCustomer(c)
        setVisits(v)
        setCommitments(cm)
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load customer.'))
      .finally(() => setLoading(false))
  }, [id])

  if (loading) return <LoadingState label="Loading customer history..." />
  if (!customer) return <ErrorBanner message={error || 'Customer not found.'} />

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/customers"
          className="inline-flex items-center gap-1 text-xs font-semibold text-[#5a5148] hover:text-[#d95314]"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Customers
        </Link>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-display font-semibold text-[#1a1714]">{customer.name}</h1>
          <StatusBadge value="inferred" label={humanizeLabel(customer.customer_type)} />
        </div>
        <div className="mt-2 flex flex-wrap gap-4 text-xs text-[#5a5148]">
          {customer.contact_person && <span>Contact: {customer.contact_person}</span>}
          {customer.phone && (
            <span className="inline-flex items-center gap-1">
              <Phone className="h-3.5 w-3.5" /> {customer.phone}
            </span>
          )}
          {customer.email && (
            <span className="inline-flex items-center gap-1">
              <Mail className="h-3.5 w-3.5" /> {customer.email}
            </span>
          )}
          {(customer.address || customer.city) && (
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3.5 w-3.5" /> {[customer.address, customer.city].filter(Boolean).join(', ')}
            </span>
          )}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-5 space-y-3">
          <h2 className="text-base font-bold text-[#1a1714]">Visit History ({visits.length})</h2>
          {visits.length === 0 ? (
            <p className="text-sm text-[#5a5148]/75">No visits recorded for this customer yet.</p>
          ) : (
            <div className="divide-y divide-[rgba(26,23,20,0.09)]">
              {visits.map((v) => (
                <Link
                  key={v.id}
                  to={`/visits/${v.id}`}
                  className="block py-3 hover:bg-[#f7f3ec] px-2 -mx-2 rounded-[12px]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-[#1a1714]">
                      {formatDate(v.visit_date)} · {humanizeLabel(v.visit_category)}
                    </span>
                    <StatusBadge value={v.status} />
                  </div>
                  <p className="mt-1 text-xs text-[#5a5148]">
                    {v.summary_snippet || `Recorded by ${v.executive_name}`}
                  </p>
                </Link>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-5 space-y-3">
          <h2 className="text-base font-bold text-[#1a1714]">Commitments ({commitments.length})</h2>
          {commitments.length === 0 ? (
            <p className="text-sm text-[#5a5148]/75">No tracked commitments.</p>
          ) : (
            <div className="space-y-2.5">
              {commitments.map((c) => (
                <div key={c.id} className="rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#f7f3ec] p-3 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[#5a5148] uppercase">
                      {c.owner_type === 'employee' ? 'Our Promise' : 'Customer Promise'} · {humanizeLabel(c.commitment_type)}
                    </span>
                    <StatusBadge value={c.status} />
                  </div>
                  <p className="mt-1 font-medium text-[#1a1714]">{c.description}</p>
                  <p className="mt-1 text-xs text-[#5a5148]">
                    {c.amount_or_quantity ? `${c.amount_or_quantity} · ` : ''}
                    Due: {formatDate(c.due_date)}
                  </p>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
