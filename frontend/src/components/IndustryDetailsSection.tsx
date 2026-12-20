import { useState } from 'react'
import { Briefcase, Plus, ShieldAlert, Stethoscope, Trash2 } from 'lucide-react'
import type {
  FMCGDetailsSchema,
  IndustryDetailsSchema,
  InsuranceDetailsSchema,
  PharmaDetailsSchema,
} from '../types'

function TagListInput({
  label,
  items,
  placeholder,
  onChange,
}: {
  label: string
  items: string[]
  placeholder: string
  onChange: (next: string[]) => void
}) {
  const [draft, setDraft] = useState('')
  const add = () => {
    const val = draft.trim()
    if (!val) return
    onChange([...items, val])
    setDraft('')
  }
  return (
    <div className="space-y-1">
      <label className="text-[11px] font-semibold uppercase tracking-wide text-[#5a5148]">
        {label}
      </label>
      <div className="space-y-1">
        {items.map((item, idx) => (
          <div key={idx} className="flex items-center gap-1.5">
            <input
              type="text"
              value={item}
              onChange={(e) => {
                const next = [...items]
                next[idx] = e.target.value
                onChange(next)
              }}
              className="flex-1 rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1 text-xs"
            />
            <button
              type="button"
              onClick={() => onChange(items.filter((_, i) => i !== idx))}
              className="p-1 text-[#5a5148] hover:text-[#cc241d]"
              aria-label="Remove item"
            >
              <Trash2 className="h-3 w-3" />
            </button>
          </div>
        ))}
      </div>
      <div className="flex gap-1.5">
        <input
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              add()
            }
          }}
          placeholder={placeholder}
          className="flex-1 rounded-lg border border-dashed border-[rgba(26,23,20,0.2)] bg-[#f7f3ec]/60 px-2.5 py-1 text-xs"
        />
        <button
          type="button"
          onClick={add}
          className="inline-flex items-center gap-1 rounded-lg border border-[rgba(26,23,20,0.2)] bg-[#fffdf8] px-2 py-1 text-xs font-medium text-[#2e2a27]"
        >
          <Plus className="h-3 w-3" /> Add
        </button>
      </div>
    </div>
  )
}

export function categoryToIndustry(category: string): 'fmcg' | 'pharma' | 'insurance' | 'general' {
  const cat = (category || '').toLowerCase()
  if (cat === 'doctor_call' || cat === 'pharma') return 'pharma'
  if (cat === 'inspection' || cat === 'insurance') return 'insurance'
  if (cat === 'sales_visit' || cat === 'collection' || cat === 'follow_up' || cat === 'complaint') {
    return 'fmcg'
  }
  return 'general'
}

const DEFAULT_FMCG: FMCGDetailsSchema = {
  stock_availability: 'Not provided',
  collections_received: 'Not provided',
  damaged_or_returned: [],
  competitor_activity: [],
  shelf_visibility: 'Not provided',
  promotional_requirements: [],
}

const DEFAULT_PHARMA: PharmaDetailsSchema = {
  facility_or_doctor: 'Not provided',
  products_discussed: [],
  samples_discussed_or_provided: [],
  product_availability: 'Not provided',
  stock_requirements: [],
  product_feedback: 'Not provided',
  business_inquiries: [],
  requested_information: [],
}

const DEFAULT_INSURANCE: InsuranceDetailsSchema = {
  site_or_property: 'Not provided',
  claim_or_policy_ref: 'Not provided',
  inspection_purpose: 'Not provided',
  observed_damage: [],
  reported_incident: 'Not provided',
  documents_received: [],
  documents_pending: [],
  evidence_references: [],
  verification_requirements: [],
  observation_basis: 'not_provided',
}

export function IndustryDetailsSection({
  visitCategory,
  value,
  onChange,
}: {
  visitCategory: string
  value?: IndustryDetailsSchema | null
  onChange: (next: IndustryDetailsSchema) => void
}) {
  const mode = categoryToIndustry(visitCategory)
  if (mode === 'general') return null

  const details: IndustryDetailsSchema = value || {}

  if (mode === 'fmcg') {
    const fmcg = details.fmcg || DEFAULT_FMCG
    const patch = (partial: Partial<FMCGDetailsSchema>) =>
      onChange({ ...details, fmcg: { ...fmcg, ...partial } })
    return (
      <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:p-5 space-y-4">
        <div className="flex items-center gap-2">
          <Briefcase className="h-4 w-4 text-[#d95314]" />
          <div>
            <h3 className="text-sm font-bold text-[#1a1714]">FMCG Retail Details</h3>
            <p className="text-[11px] text-[#5a5148]">
              Shown automatically for sales, follow-up, collection & complaint visits.
            </p>
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="text-[11px] font-semibold uppercase text-[#5a5148]">
              Stock Availability
            </label>
            <input
              type="text"
              value={fmcg.stock_availability}
              onChange={(e) => patch({ stock_availability: e.target.value })}
              className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] px-2.5 py-1.5 text-xs"
            />
          </div>
          <div>
            <label className="text-[11px] font-semibold uppercase text-[#5a5148]">
              Collections Received
            </label>
            <input
              type="text"
              value={fmcg.collections_received}
              onChange={(e) => patch({ collections_received: e.target.value })}
              className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] px-2.5 py-1.5 text-xs"
            />
          </div>
          <div>
            <label className="text-[11px] font-semibold uppercase text-[#5a5148]">
              Shelf Visibility
            </label>
            <input
              type="text"
              value={fmcg.shelf_visibility}
              onChange={(e) => patch({ shelf_visibility: e.target.value })}
              className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] px-2.5 py-1.5 text-xs"
            />
          </div>
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <TagListInput
            label="Damaged / Returned"
            items={fmcg.damaged_or_returned}
            placeholder="e.g. 2 torn cartons"
            onChange={(damaged_or_returned) => patch({ damaged_or_returned })}
          />
          <TagListInput
            label="Competitor Activity"
            items={fmcg.competitor_activity}
            placeholder="e.g. Brand X scheme"
            onChange={(competitor_activity) => patch({ competitor_activity })}
          />
          <TagListInput
            label="Promotional Needs"
            items={fmcg.promotional_requirements}
            placeholder="e.g. shelf poster"
            onChange={(promotional_requirements) => patch({ promotional_requirements })}
          />
        </div>
      </section>
    )
  }

  if (mode === 'pharma') {
    const pharma = details.pharma || DEFAULT_PHARMA
    const patch = (partial: Partial<PharmaDetailsSchema>) =>
      onChange({ ...details, pharma: { ...pharma, ...partial } })
    return (
      <section className="rounded-[14px] border border-[#458588]/30 bg-[#f4faf9] p-4 sm:p-5 space-y-4">
        <div className="flex items-center gap-2">
          <Stethoscope className="h-4 w-4 text-[#458588]" />
          <div>
            <h3 className="text-sm font-bold text-[#1a1714]">Pharma Representative Details</h3>
            <p className="text-[11px] text-[#5a5148]">
              Business &amp; availability notes only — no medical advice, prescription guidance, or patient PII.
            </p>
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="text-[11px] font-semibold uppercase text-[#5a5148]">
              Doctor / Pharmacy / Hospital
            </label>
            <input
              type="text"
              value={pharma.facility_or_doctor}
              onChange={(e) => patch({ facility_or_doctor: e.target.value })}
              className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-white px-2.5 py-1.5 text-xs"
            />
          </div>
          <div>
            <label className="text-[11px] font-semibold uppercase text-[#5a5148]">
              Product Availability
            </label>
            <input
              type="text"
              value={pharma.product_availability}
              onChange={(e) => patch({ product_availability: e.target.value })}
              className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-white px-2.5 py-1.5 text-xs"
            />
          </div>
          <div>
            <label className="text-[11px] font-semibold uppercase text-[#5a5148]">
              Product Feedback
            </label>
            <input
              type="text"
              value={pharma.product_feedback}
              onChange={(e) => patch({ product_feedback: e.target.value })}
              className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-white px-2.5 py-1.5 text-xs"
            />
          </div>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <TagListInput
            label="Products Discussed"
            items={pharma.products_discussed}
            placeholder="Add product name"
            onChange={(products_discussed) => patch({ products_discussed })}
          />
          <TagListInput
            label="Samples Discussed / Provided"
            items={pharma.samples_discussed_or_provided}
            placeholder="e.g. 5 demo strips"
            onChange={(samples_discussed_or_provided) => patch({ samples_discussed_or_provided })}
          />
          <TagListInput
            label="Stock Requirements"
            items={pharma.stock_requirements}
            placeholder="e.g. 30 strips"
            onChange={(stock_requirements) => patch({ stock_requirements })}
          />
          <TagListInput
            label="Business Inquiries"
            items={pharma.business_inquiries}
            placeholder="Distributor or margin query"
            onChange={(business_inquiries) => patch({ business_inquiries })}
          />
          <TagListInput
            label="Requested Product Info"
            items={pharma.requested_information}
            placeholder="e.g. brochure / MRP sheet"
            onChange={(requested_information) => patch({ requested_information })}
          />
        </div>
      </section>
    )
  }

  const ins = details.insurance || DEFAULT_INSURANCE
  const patch = (partial: Partial<InsuranceDetailsSchema>) =>
    onChange({ ...details, insurance: { ...ins, ...partial } })
  return (
    <section className="rounded-[14px] border border-[#d79921]/35 bg-[#fbf7ec] p-4 sm:p-5 space-y-4">
      <div className="flex items-center gap-2">
        <ShieldAlert className="h-4 w-4 text-[#b57614]" />
        <div>
          <h3 className="text-sm font-bold text-[#1a1714]">Insurance Site Inspection Details</h3>
          <p className="text-[11px] text-[#5a5148]">
            Distinguishes reported statements from independently verified observations — not a final claim decision.
          </p>
        </div>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <label className="text-[11px] font-semibold uppercase text-[#5a5148]">
            Site / Property
          </label>
          <input
            type="text"
            value={ins.site_or_property}
            onChange={(e) => patch({ site_or_property: e.target.value })}
            className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-white px-2.5 py-1.5 text-xs"
          />
        </div>
        <div>
          <label className="text-[11px] font-semibold uppercase text-[#5a5148]">
            Claim / Policy Ref
          </label>
          <input
            type="text"
            value={ins.claim_or_policy_ref}
            onChange={(e) => patch({ claim_or_policy_ref: e.target.value })}
            className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-white px-2.5 py-1.5 text-xs font-mono"
          />
        </div>
        <div>
          <label className="text-[11px] font-semibold uppercase text-[#5a5148]">
            Inspection Purpose
          </label>
          <input
            type="text"
            value={ins.inspection_purpose}
            onChange={(e) => patch({ inspection_purpose: e.target.value })}
            className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-white px-2.5 py-1.5 text-xs"
          />
        </div>
        <div>
          <label className="text-[11px] font-semibold uppercase text-[#5a5148]">
            Observation Basis
          </label>
          <select
            value={ins.observation_basis}
            onChange={(e) =>
              patch({
                observation_basis: e.target.value as InsuranceDetailsSchema['observation_basis'],
              })
            }
            className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-white px-2.5 py-1.5 text-xs"
          >
            <option value="not_provided">Not provided</option>
            <option value="reported">Reported by site/customer</option>
            <option value="independently_verified">Independently verified</option>
            <option value="mixed">Mixed (reported + verified)</option>
          </select>
        </div>
      </div>
      <div>
        <label className="text-[11px] font-semibold uppercase text-[#5a5148]">
          Reported Incident Summary
        </label>
        <textarea
          rows={2}
          value={ins.reported_incident}
          onChange={(e) => patch({ reported_incident: e.target.value })}
          className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-white px-2.5 py-1.5 text-xs"
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <TagListInput
          label="Observed Damage"
          items={ins.observed_damage}
          placeholder="e.g. roof seepage north wing"
          onChange={(observed_damage) => patch({ observed_damage })}
        />
        <TagListInput
          label="Documents Received"
          items={ins.documents_received}
          placeholder="e.g. signed invoice"
          onChange={(documents_received) => patch({ documents_received })}
        />
        <TagListInput
          label="Documents Pending"
          items={ins.documents_pending}
          placeholder="e.g. fire NOC copy"
          onChange={(documents_pending) => patch({ documents_pending })}
        />
        <TagListInput
          label="Evidence References"
          items={ins.evidence_references}
          placeholder="e.g. photo batch #4"
          onChange={(evidence_references) => patch({ evidence_references })}
        />
        <TagListInput
          label="Verification Requirements"
          items={ins.verification_requirements}
          placeholder="e.g. check repair estimate"
          onChange={(verification_requirements) => patch({ verification_requirements })}
        />
      </div>
    </section>
  )
}
