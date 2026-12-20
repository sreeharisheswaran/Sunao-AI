import { useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Plus,
  Quote,
  Save,
  Sparkles,
  Trash2,
} from 'lucide-react'
import type { ActionItemSchema, CommitmentItemSchema, VisitReportSchema } from '../types'
import { IndustryDetailsSection } from './IndustryDetailsSection'
import { StatusBadge } from './StatusBadge'

function ListEditor({
  label,
  items,
  onChange,
  placeholder,
  disabled,
}: {
  label: string
  items: string[]
  onChange: (next: string[]) => void
  placeholder: string
  disabled?: boolean
}) {
  const [draft, setDraft] = useState('')
  const add = () => {
    const val = draft.trim()
    if (!val) return
    onChange([...items, val])
    setDraft('')
  }
  return (
    <div className="space-y-1.5">
      <label className="text-xs font-semibold text-[#5a5148] uppercase tracking-wide">
        {label}
      </label>
      <div className="space-y-1.5">
        {items.length === 0 && (
          <p className="text-xs text-[#5a5148]/75 italic">None recorded</p>
        )}
        {items.map((item, idx) => (
          <div key={idx} className="flex items-center gap-2">
            <input
              type="text"
              value={item}
              disabled={disabled}
              onChange={(e) => {
                const next = [...items]
                next[idx] = e.target.value
                onChange(next)
              }}
              className="flex-1 rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-1.5 text-sm text-[#1a1714] focus:border-[#d95314] focus:outline-none disabled:bg-[#f7f3ec]"
            />
            {!disabled && (
              <button
                type="button"
                onClick={() => onChange(items.filter((_, i) => i !== idx))}
                className="rounded-lg p-1.5 text-[#5a5148]/75 hover:bg-[#fdf0ee] hover:text-[#cc241d]"
                aria-label="Remove item"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        ))}
      </div>
      {!disabled && (
        <div className="flex gap-2 pt-1">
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
            className="flex-1 rounded-lg border border-dashed border-[rgba(26,23,20,0.22)] bg-[#f7f3ec]/70 px-3 py-1.5 text-xs focus:border-[#d95314] focus:bg-[#fffdf8] focus:outline-none"
          />
          <button
            type="button"
            onClick={add}
            className="inline-flex items-center gap-1 rounded-lg border border-[rgba(26,23,20,0.22)] bg-[#fffdf8] px-2.5 py-1.5 text-xs font-medium text-[#2e2a27] hover:bg-[#f7f3ec]"
          >
            <Plus className="h-3.5 w-3.5" /> Add
          </button>
        </div>
      )}
    </div>
  )
}

export function ReportEditor({
  report,
  sourceMode,
  modelName,
  warnings,
  saving,
  onChange,
  onSaveDraft,
}: {
  report: VisitReportSchema
  sourceMode: string
  modelName: string
  warnings: string[]
  saving: boolean
  onChange: (next: VisitReportSchema) => void
  onSaveDraft: () => void
}) {
  const update = <K extends keyof VisitReportSchema>(key: K, val: VisitReportSchema[K]) => {
    onChange({ ...report, [key]: val })
  }

  const addCommitment = () => {
    const empty: CommitmentItemSchema = {
      owner_type: 'employee',
      commitment_type: 'other',
      description: '',
      amount_or_quantity: 'Not provided',
      due_date_iso: null,
      due_date_raw: 'Not provided',
      confidence: 'confirmed',
    }
    update('commitments_made', [...report.commitments_made, empty])
  }

  const addActionItem = () => {
    const empty: ActionItemSchema = {
      title: '',
      description: '',
      responsible_person: report.visit_information.employee_name || 'Not provided',
      responsible_role: 'employee',
      due_date_iso: null,
      due_date_raw: 'Not provided',
      priority: 'medium',
      confidence: 'confirmed',
    }
    update('action_items', [...report.action_items, empty])
  }

  return (
    <div className="space-y-5">
      {/* Header / Source Provenance */}
      <div className="sunao-card flex flex-wrap items-center justify-between gap-3 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <Sparkles className="h-4 w-4 text-[#d95314]" />
          <h2 className="font-display text-xl font-semibold text-[#1a1714]">
            Structured Visit Report
          </h2>
          <StatusBadge
            value={sourceMode}
            label={
              sourceMode === 'openai_structured'
                ? 'AI Structured'
                : sourceMode === 'seeded_demo'
                  ? 'Seeded Sample'
                  : 'Manual Entry'
            }
          />
          <span className="text-xs text-[#5a5148] font-mono">{modelName}</span>
        </div>
        <button
          type="button"
          disabled={saving}
          onClick={onSaveDraft}
          className="sunao-btn-ghost !py-2 !px-3.5 !text-xs"
        >
          <Save className="h-3.5 w-3.5" /> Save Draft Changes
        </button>
      </div>

      {/* Extraction Warnings */}
      {warnings.length > 0 && (
        <div className="rounded-[12px] border border-[#d79921]/35 bg-[#fbf3df] p-4 space-y-1.5">
          <p className="flex items-center gap-2 text-xs font-bold text-[#1a1714] uppercase">
            <AlertTriangle className="h-4 w-4 text-[#b57614]" /> Review Warnings
          </p>
          <ul className="list-disc pl-5 text-sm text-[#1a1714] space-y-0.5">
            {warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Uncertain / Clarification Questions */}
      {report.uncertain_or_unclear_items.length > 0 && (
        <div className="rounded-[12px] border border-[#d95314]/30 bg-[#fff4e6] p-4 space-y-2.5">
          <p className="text-xs font-bold text-[#7a2c08] uppercase">
            Unclear Details — Please Clarify
          </p>
          <div className="grid gap-2.5 sm:grid-cols-2">
            {report.uncertain_or_unclear_items.map((item, idx) => (
              <div key={idx} className="rounded-lg border border-[#d95314]/30 bg-[#fffdf8] p-3 text-xs">
                <p className="font-semibold text-[#1a1714]">“{item.phrase}”</p>
                <p className="mt-1 text-[#5a5148]">{item.reason}</p>
                <p className="mt-1.5 font-medium text-[#b5410e]">{item.clarification_question}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 1. Visit Information */}
      <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:p-5 space-y-4">
        <h3 className="text-sm font-bold text-[#1a1714]">1. Visit Information</h3>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {(
            [
              ['employee_name', 'Employee Name'],
              ['customer_name', 'Customer / Shop / Site'],
              ['visit_date', 'Visit Date'],
              ['visit_time', 'Visit Time'],
              ['location', 'Location'],
              ['visit_category', 'Visit Category'],
              ['visit_purpose', 'Visit Purpose'],
            ] as const
          ).map(([field, label]) => (
            <div key={field}>
              <label className="text-xs font-medium text-[#5a5148]">{label}</label>
              <input
                type="text"
                value={report.visit_information[field] || ''}
                onChange={(e) =>
                  update('visit_information', {
                    ...report.visit_information,
                    [field]: e.target.value,
                  })
                }
                className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm text-[#1a1714] focus:border-[#d95314] focus:outline-none"
              />
            </div>
          ))}
        </div>
      </section>

      {/* 2. Visit Summary */}
      <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:p-5 space-y-4">
        <h3 className="text-sm font-bold text-[#1a1714]">2. Visit Summary</h3>
        <div>
          <label className="text-xs font-medium text-[#5a5148]">Executive Summary</label>
          <textarea
            rows={3}
            value={report.visit_summary.summary}
            onChange={(e) =>
              update('visit_summary', { ...report.visit_summary, summary: e.target.value })
            }
            className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm focus:border-[#d95314] focus:outline-none"
          />
        </div>
        <ListEditor
          label="Main Discussion Points"
          items={report.visit_summary.main_discussion_points}
          onChange={(main_discussion_points) =>
            update('visit_summary', { ...report.visit_summary, main_discussion_points })
          }
          placeholder="Add discussion point..."
        />
        <div>
          <label className="text-xs font-medium text-[#5a5148]">Customer Feedback</label>
          <input
            type="text"
            value={report.visit_summary.customer_feedback}
            onChange={(e) =>
              update('visit_summary', {
                ...report.visit_summary,
                customer_feedback: e.target.value,
              })
            }
            className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm focus:border-[#d95314] focus:outline-none"
          />
        </div>
        <ListEditor
          label="Business Observations"
          items={report.visit_summary.business_observations || []}
          onChange={(business_observations) =>
            update('visit_summary', { ...report.visit_summary, business_observations })
          }
          placeholder="Add market/competitor/shelf observation..."
        />
      </section>

      {/* Structured Orders & Payments (Sunao v2 Action Plan) */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-[#1a1714]">Orders Discussed</h3>
            <button
              type="button"
              onClick={() =>
                update('orders', [
                  ...(report.orders || []),
                  {
                    product: 'Not provided',
                    quantity: 'Not provided',
                    estimated_value: 'Not provided',
                    status: 'confirmed',
                    delivery_deadline_iso: null,
                    delivery_deadline_raw: 'Not provided',
                    confidence: 'confirmed',
                  },
                ])
              }
              className="inline-flex items-center gap-1 rounded-lg border border-[#d95314]/30 bg-[#ff7a3a]/12 px-2.5 py-1 text-xs font-semibold text-[#b5410e]"
            >
              <Plus className="h-3.5 w-3.5" /> Add Order
            </button>
          </div>
          {!(report.orders || []).length ? (
            <p className="text-xs text-[#5a5148]/80 italic">No structured orders captured.</p>
          ) : (
            <div className="space-y-2.5">
              {(report.orders || []).map((ord, idx) => (
                <div key={idx} className="rounded-[10px] border border-[rgba(26,23,20,0.12)] bg-[#f7f3ec]/70 p-3 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <select
                      value={ord.status}
                      onChange={(e) => {
                        const next = [...(report.orders || [])]
                        next[idx] = { ...ord, status: e.target.value as NonNullable<VisitReportSchema['orders']>[number]['status'] }
                        update('orders', next)
                      }}
                      className="rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2 py-1 text-xs font-medium"
                    >
                      <option value="confirmed">Confirmed</option>
                      <option value="tentative">Tentative</option>
                      <option value="pending">Pending</option>
                      <option value="cancelled">Cancelled</option>
                    </select>
                    <button
                      type="button"
                      onClick={() => update('orders', (report.orders || []).filter((_, i) => i !== idx))}
                      className="text-[#5a5148] hover:text-[#cc241d]"
                      aria-label="Delete order"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      value={ord.quantity}
                      placeholder="Quantity (e.g. 50 cartons)"
                      onChange={(e) => {
                        const next = [...(report.orders || [])]
                        next[idx] = { ...ord, quantity: e.target.value }
                        update('orders', next)
                      }}
                      className="rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="text"
                      value={ord.product}
                      placeholder="Product / SKU"
                      onChange={(e) => {
                        const next = [...(report.orders || [])]
                        next[idx] = { ...ord, product: e.target.value }
                        update('orders', next)
                      }}
                      className="rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1.5 text-xs"
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-[#1a1714]">Payment Details</h3>
            <button
              type="button"
              onClick={() =>
                update('payment_details', [
                  ...(report.payment_details || []),
                  {
                    amount: 'Not provided',
                    status: 'pending',
                    expected_date_iso: null,
                    expected_date_raw: 'Not provided',
                    notes: 'Not provided',
                    confidence: 'confirmed',
                  },
                ])
              }
              className="inline-flex items-center gap-1 rounded-lg border border-[#d95314]/30 bg-[#ff7a3a]/12 px-2.5 py-1 text-xs font-semibold text-[#b5410e]"
            >
              <Plus className="h-3.5 w-3.5" /> Add Payment
            </button>
          </div>
          {!(report.payment_details || []).length ? (
            <p className="text-xs text-[#5a5148]/80 italic">No structured payments captured.</p>
          ) : (
            <div className="space-y-2.5">
              {(report.payment_details || []).map((pay, idx) => (
                <div key={idx} className="rounded-[10px] border border-[rgba(26,23,20,0.12)] bg-[#f7f3ec]/70 p-3 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <select
                      value={pay.status}
                      onChange={(e) => {
                        const next = [...(report.payment_details || [])]
                        next[idx] = { ...pay, status: e.target.value as NonNullable<VisitReportSchema['payment_details']>[number]['status'] }
                        update('payment_details', next)
                      }}
                      className="rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2 py-1 text-xs font-medium"
                    >
                      <option value="pending">Pending</option>
                      <option value="promised">Promised</option>
                      <option value="received">Received</option>
                      <option value="overdue">Overdue</option>
                    </select>
                    <button
                      type="button"
                      onClick={() => update('payment_details', (report.payment_details || []).filter((_, i) => i !== idx))}
                      className="text-[#5a5148] hover:text-[#cc241d]"
                      aria-label="Delete payment"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      value={pay.amount}
                      placeholder="Amount (e.g. Rs. 45,000)"
                      onChange={(e) => {
                        const next = [...(report.payment_details || [])]
                        next[idx] = { ...pay, amount: e.target.value }
                        update('payment_details', next)
                      }}
                      className="rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="date"
                      value={pay.expected_date_iso || ''}
                      onChange={(e) => {
                        const next = [...(report.payment_details || [])]
                        next[idx] = { ...pay, expected_date_iso: e.target.value || null }
                        update('payment_details', next)
                      }}
                      className="rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1.5 text-xs"
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* 3. Customer Requirements */}
      <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:p-5 space-y-4">
        <h3 className="text-sm font-bold text-[#1a1714]">3. Customer Requirements</h3>
        <div className="grid gap-4 lg:grid-cols-3">
          <ListEditor
            label="Products / Services"
            items={report.customer_requirements.products_or_services_requested}
            onChange={(products_or_services_requested) =>
              update('customer_requirements', {
                ...report.customer_requirements,
                products_or_services_requested,
              })
            }
            placeholder="e.g. 20 cartons"
          />
          <ListEditor
            label="Issues / Complaints"
            items={report.customer_requirements.issues_or_complaints}
            onChange={(issues_or_complaints) =>
              update('customer_requirements', {
                ...report.customer_requirements,
                issues_or_complaints,
              })
            }
            placeholder="Add issue or complaint"
          />
          <ListEditor
            label="Special Requirements"
            items={report.customer_requirements.special_requirements}
            onChange={(special_requirements) =>
              update('customer_requirements', {
                ...report.customer_requirements,
                special_requirements,
              })
            }
            placeholder="Add delivery/special note"
          />
        </div>
      </section>

      {/* 4. Commitments Made */}
      <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-[#1a1714]">4. Commitments Made</h3>
          <button
            type="button"
            onClick={addCommitment}
            className="inline-flex items-center gap-1 rounded-lg border border-[#d95314]/30 bg-[#ff7a3a]/12 px-2.5 py-1.5 text-xs font-semibold text-[#d95314] hover:bg-[#ff7a3a]/20"
          >
            <Plus className="h-3.5 w-3.5" /> Add Commitment
          </button>
        </div>
        {report.commitments_made.length === 0 ? (
          <p className="text-sm text-[#5a5148]/75 italic">No commitments extracted.</p>
        ) : (
          <div className="space-y-3">
            {report.commitments_made.map((comm, idx) => (
              <div key={idx} className="rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#f7f3ec]/60 p-3.5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      value={comm.owner_type}
                      onChange={(e) => {
                        const next = [...report.commitments_made]
                        next[idx] = { ...comm, owner_type: e.target.value as 'employee' | 'customer' }
                        update('commitments_made', next)
                      }}
                      className="rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1 text-xs font-medium"
                    >
                      <option value="employee">Employee Promise</option>
                      <option value="customer">Customer Promise</option>
                    </select>
                    <select
                      value={comm.commitment_type}
                      onChange={(e) => {
                        const next = [...report.commitments_made]
                        next[idx] = {
                          ...comm,
                          commitment_type: e.target.value as CommitmentItemSchema['commitment_type'],
                        }
                        update('commitments_made', next)
                      }}
                      className="rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1 text-xs"
                    >
                      <option value="payment">Payment</option>
                      <option value="delivery">Delivery</option>
                      <option value="order">Order</option>
                      <option value="visit">Visit</option>
                      <option value="document">Document</option>
                      <option value="service">Service</option>
                      <option value="other">Other</option>
                    </select>
                    <StatusBadge value={comm.confidence} />
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      update(
                        'commitments_made',
                        report.commitments_made.filter((_, i) => i !== idx)
                      )
                    }
                    className="rounded-lg p-1 text-[#5a5148]/75 hover:bg-[#fdf0ee] hover:text-[#cc241d]"
                    aria-label="Delete commitment"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
                <input
                  type="text"
                  value={comm.description}
                  placeholder="Describe commitment..."
                  onChange={(e) => {
                    const next = [...report.commitments_made]
                    next[idx] = { ...comm, description: e.target.value }
                    update('commitments_made', next)
                  }}
                  className="w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-1.5 text-sm"
                />
                <div className="grid gap-2.5 sm:grid-cols-3">
                  <div>
                    <label className="text-[11px] text-[#5a5148]">Amount / Quantity</label>
                    <input
                      type="text"
                      value={comm.amount_or_quantity}
                      onChange={(e) => {
                        const next = [...report.commitments_made]
                        next[idx] = { ...comm, amount_or_quantity: e.target.value }
                        update('commitments_made', next)
                      }}
                      className="mt-0.5 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] text-[#5a5148]">Due Date (ISO)</label>
                    <input
                      type="date"
                      value={comm.due_date_iso || ''}
                      onChange={(e) => {
                        const next = [...report.commitments_made]
                        next[idx] = { ...comm, due_date_iso: e.target.value || null }
                        update('commitments_made', next)
                      }}
                      className="mt-0.5 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] text-[#5a5148]">Spoken Phrase</label>
                    <input
                      type="text"
                      value={comm.due_date_raw}
                      onChange={(e) => {
                        const next = [...report.commitments_made]
                        next[idx] = { ...comm, due_date_raw: e.target.value }
                        update('commitments_made', next)
                      }}
                      className="mt-0.5 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1.5 text-xs"
                    />
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* 5. Business Opportunities */}
      <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:p-5 space-y-4">
        <h3 className="text-sm font-bold text-[#1a1714]">5. Business Opportunities</h3>
        <div className="grid gap-4 lg:grid-cols-3">
          <ListEditor
            label="Potential Orders"
            items={report.business_opportunities.potential_orders}
            onChange={(potential_orders) =>
              update('business_opportunities', {
                ...report.business_opportunities,
                potential_orders,
              })
            }
            placeholder="Add potential order"
          />
          <ListEditor
            label="Sales Opportunities"
            items={report.business_opportunities.sales_opportunities}
            onChange={(sales_opportunities) =>
              update('business_opportunities', {
                ...report.business_opportunities,
                sales_opportunities,
              })
            }
            placeholder="Add sales lead"
          />
          <ListEditor
            label="Upsell / Cross-sell"
            items={report.business_opportunities.upselling_or_cross_selling}
            onChange={(upselling_or_cross_selling) =>
              update('business_opportunities', {
                ...report.business_opportunities,
                upselling_or_cross_selling,
              })
            }
            placeholder="Add cross-sell idea"
          />
        </div>
      </section>

      {/* 6. Action Items */}
      <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-[#1a1714]">6. Action Items</h3>
          <button
            type="button"
            onClick={addActionItem}
            className="inline-flex items-center gap-1 rounded-lg border border-[#d95314]/30 bg-[#ff7a3a]/12 px-2.5 py-1.5 text-xs font-semibold text-[#d95314] hover:bg-[#ff7a3a]/20"
          >
            <Plus className="h-3.5 w-3.5" /> Add Action
          </button>
        </div>
        {report.action_items.length === 0 ? (
          <p className="text-sm text-[#5a5148]/75 italic">No action items recorded.</p>
        ) : (
          <div className="space-y-3">
            {report.action_items.map((act, idx) => (
              <div key={idx} className="rounded-[12px] border border-[rgba(26,23,20,0.15)] bg-[#f7f3ec]/60 p-3.5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <CheckCircle2 className="h-4 w-4 text-[#d95314]" />
                    <select
                      value={act.priority}
                      onChange={(e) => {
                        const next = [...report.action_items]
                        next[idx] = { ...act, priority: e.target.value as ActionItemSchema['priority'] }
                        update('action_items', next)
                      }}
                      className="rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1 text-xs font-semibold"
                    >
                      <option value="low">Low Priority</option>
                      <option value="medium">Medium Priority</option>
                      <option value="high">High Priority</option>
                      <option value="urgent">Urgent</option>
                    </select>
                    <StatusBadge value={act.confidence} />
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      update(
                        'action_items',
                        report.action_items.filter((_, i) => i !== idx)
                      )
                    }
                    className="rounded-lg p-1 text-[#5a5148]/75 hover:bg-[#fdf0ee] hover:text-[#cc241d]"
                    aria-label="Delete action item"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
                <input
                  type="text"
                  value={act.title}
                  placeholder="Action title..."
                  onChange={(e) => {
                    const next = [...report.action_items]
                    next[idx] = { ...act, title: e.target.value }
                    update('action_items', next)
                  }}
                  className="w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-3 py-1.5 text-sm font-medium"
                />
                <div className="grid gap-2.5 sm:grid-cols-3">
                  <div>
                    <label className="text-[11px] text-[#5a5148]">Responsible Person</label>
                    <input
                      type="text"
                      value={act.responsible_person}
                      onChange={(e) => {
                        const next = [...report.action_items]
                        next[idx] = { ...act, responsible_person: e.target.value }
                        update('action_items', next)
                      }}
                      className="mt-0.5 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] text-[#5a5148]">Role</label>
                    <select
                      value={act.responsible_role}
                      onChange={(e) => {
                        const next = [...report.action_items]
                        next[idx] = {
                          ...act,
                          responsible_role: e.target.value as ActionItemSchema['responsible_role'],
                        }
                        update('action_items', next)
                      }}
                      className="mt-0.5 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1.5 text-xs"
                    >
                      <option value="employee">Employee</option>
                      <option value="manager">Manager</option>
                      <option value="customer">Customer</option>
                      <option value="other">Other</option>
                    </select>
                  </div>
                  <div>
                    <label className="text-[11px] text-[#5a5148]">Deadline</label>
                    <input
                      type="date"
                      value={act.due_date_iso || ''}
                      onChange={(e) => {
                        const next = [...report.action_items]
                        next[idx] = { ...act, due_date_iso: e.target.value || null }
                        update('action_items', next)
                      }}
                      className="mt-0.5 w-full rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1.5 text-xs"
                    />
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Dynamic Industry Template (FMCG / Pharma / Insurance) */}
      <IndustryDetailsSection
        visitCategory={report.visit_information.visit_category}
        value={report.industry_details}
        onChange={(industry_details) => update('industry_details', industry_details)}
      />

      {/* 7. Follow-up & 8. Important Warnings */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] p-4 sm:p-5 space-y-3">
          <h3 className="text-sm font-bold text-[#1a1714]">7. Next Follow-up</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="text-xs font-medium text-[#5a5148]">Follow-up Date</label>
              <input
                type="date"
                value={report.follow_up.next_follow_up_date_iso || ''}
                onChange={(e) =>
                  update('follow_up', {
                    ...report.follow_up,
                    next_follow_up_date_iso: e.target.value || null,
                  })
                }
                className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[#5a5148]">Suggested Channel</label>
              <select
                value={report.follow_up.suggested_channel}
                onChange={(e) =>
                  update('follow_up', {
                    ...report.follow_up,
                    suggested_channel: e.target.value as 'whatsapp' | 'sms' | 'email',
                  })
                }
                className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm"
              >
                <option value="whatsapp">WhatsApp</option>
                <option value="sms">SMS</option>
                <option value="email">Email</option>
              </select>
            </div>
          </div>
          <div>
            <label className="text-xs font-medium text-[#5a5148]">Follow-up Purpose</label>
            <textarea
              rows={2}
              value={report.follow_up.purpose}
              onChange={(e) =>
                update('follow_up', { ...report.follow_up, purpose: e.target.value })
              }
              className="mt-1 w-full rounded-lg border border-[rgba(26,23,20,0.15)] px-3 py-2 text-sm"
            />
          </div>
        </section>

        <section className="rounded-[14px] border border-[#cc241d]/30 bg-[#fdf0ee] p-4 sm:p-5 space-y-3">
          <h3 className="text-sm font-bold text-[#7f1a16]">8. Important Warnings</h3>
          <ListEditor
            label="Pending Payments"
            items={report.important_warnings.pending_payments}
            onChange={(pending_payments) =>
              update('important_warnings', { ...report.important_warnings, pending_payments })
            }
            placeholder="Flag pending payment"
          />
          <ListEditor
            label="Missed Commitments"
            items={report.important_warnings.missed_commitments}
            onChange={(missed_commitments) =>
              update('important_warnings', { ...report.important_warnings, missed_commitments })
            }
            placeholder="Flag missed commitment"
          />
          <ListEditor
            label="Unresolved Complaints"
            items={report.important_warnings.unresolved_complaints}
            onChange={(unresolved_complaints) =>
              update('important_warnings', {
                ...report.important_warnings,
                unresolved_complaints,
              })
            }
            placeholder="Flag unresolved complaint"
          />
          <ListEditor
            label="Urgent Matters"
            items={report.important_warnings.urgent_matters}
            onChange={(urgent_matters) =>
              update('important_warnings', { ...report.important_warnings, urgent_matters })
            }
            placeholder="Flag urgent escalation"
          />
        </section>
      </div>

      {/* Transcript Fact Grounding */}
      {(report.source_fact_grounding.length > 0 ||
        (report.evidence_quotes || []).length > 0 ||
        report.missing_fields.length > 0) && (
        <section className="rounded-[14px] border border-[rgba(26,23,20,0.15)] bg-[#f7f3ec] p-4 space-y-3">
          {report.source_fact_grounding.length > 0 && (
            <div>
              <p className="flex items-center gap-1.5 text-xs font-bold text-[#5a5148] uppercase">
                <Quote className="h-3.5 w-3.5" /> Grounding Quotes from Transcript
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                {report.source_fact_grounding.map((q, i) => (
                  <span
                    key={i}
                    className="rounded-lg border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] px-2.5 py-1 text-xs text-[#2e2a27]"
                  >
                    “{q}”
                  </span>
                ))}
              </div>
            </div>
          )}
          {(report.evidence_quotes || []).length > 0 && (
            <div>
              <p className="text-xs font-bold text-[#5a5148] uppercase">
                Fact Support Evidence
              </p>
              <div className="mt-1.5 space-y-1">
                {(report.evidence_quotes || []).map((eq, i) => (
                  <div
                    key={i}
                    className="flex flex-wrap items-center gap-2 rounded-lg border border-[rgba(26,23,20,0.12)] bg-[#fffdf8] px-2.5 py-1.5 text-xs"
                  >
                    <span className="font-mono text-[10px] uppercase text-[#5a5148]">{eq.field}</span>
                    <span className="text-[#1a1714]">“{eq.quote}”</span>
                    <span
                      className={`ml-auto rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        eq.support_type === 'explicit'
                          ? 'bg-[#689d6a]/15 text-[#2d573d]'
                          : eq.support_type === 'uncertain'
                            ? 'bg-[#fbf3df] text-[#9b6a0a]'
                            : 'bg-[#458588]/15 text-[#2c5e60]'
                      }`}
                    >
                      {eq.support_type}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
          {report.missing_fields.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              <span className="font-semibold text-[#5a5148]">Missing fields:</span>
              {report.missing_fields.map((f) => (
                <span key={f} className="rounded-md bg-[#e1d9cb] px-2 py-0.5 font-mono text-[11px] text-[#2e2a27]">
                  {f}
                </span>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  )
}
