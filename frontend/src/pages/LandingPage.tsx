import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Check, Maximize2, Mic, ShieldCheck } from 'lucide-react'
import { SunaoMark } from '../components/SunaoMark'
import { useAuth } from '../lib/auth'

type SchemaTab = 'visit_info' | 'commitments' | 'action_items' | 'warnings'

const SCHEMA_TABS: Array<{
  key: SchemaTab
  title: string
  caption: string
  lines: Array<{ k: string; v: string }>
}> = [
  {
    key: 'visit_info',
    title: 'Visit Info',
    caption: 'customer, date, category, location',
    lines: [
      { k: '"customer_name"', v: '"Sharma General Store"' },
      { k: '"employee_name"', v: '"Ravi Verma"' },
      { k: '"visit_category"', v: '"sales_visit"' },
      { k: '"location"', v: '"Sector 18 Market, Noida"' },
    ],
  },
  {
    key: 'commitments',
    title: 'Commitments',
    caption: 'employee vs customer promises',
    lines: [
      { k: '"owner_type"', v: '"customer"' },
      { k: '"commitment_type"', v: '"order"' },
      { k: '"amount_or_quantity"', v: '"20 cartons"' },
      { k: '"due_date_raw"', v: '"Friday tak"' },
    ],
  },
  {
    key: 'action_items',
    title: 'Action Items',
    caption: 'owner, deadline, priority',
    lines: [
      { k: '"title"', v: '"Verify pending payment clearance"' },
      { k: '"responsible_person"', v: '"Ravi Verma"' },
      { k: '"due_date_raw"', v: '"kal tak"' },
      { k: '"priority"', v: '"urgent"' },
    ],
  },
  {
    key: 'warnings',
    title: 'Warnings',
    caption: 'overdue, complaints, pending dues',
    lines: [
      { k: '"pending_payments"', v: '["Last order payment pending"]' },
      { k: '"unresolved_complaints"', v: '[]' },
      { k: '"missing_fields"', v: '["payment_amount", "sku"]' },
      { k: '"confidence"', v: '"confirmed"' },
    ],
  },
]

type ShelfKey = 'fmcg' | 'pharma' | 'insurance'

const SHELF_CARDS: Record<
  ShelfKey,
  Array<{ title: string; subtitle: string; tag: string; bg: string; fg: string; accent: string }>
> = {
  fmcg: [
    {
      title: 'Sharma General Store',
      subtitle: '20 cartons confirmed · payment kal tak',
      tag: 'RETAIL ORDER',
      bg: '#244638',
      fg: '#f7f3ec',
      accent: '#ff7a3a',
    },
    {
      title: 'Patel Supermart',
      subtitle: '3 damaged cartons · credit note due',
      tag: 'COMPLAINT',
      bg: '#8a3222',
      fg: '#fffdf8',
      accent: '#f7d08a',
    },
    {
      title: 'Gupta Kirana Mart',
      subtitle: 'Repeat oil SKU mix · festive display',
      tag: 'UPSELL LEAD',
      bg: '#2a4d5c',
      fg: '#f7f3ec',
      accent: '#8ec07c',
    },
    {
      title: 'Verma Provisions',
      subtitle: 'Invoice Rs. 24,000 pending collection',
      tag: 'COLLECTION',
      bg: '#b87616',
      fg: '#1a1714',
      accent: '#1a1714',
    },
    {
      title: 'Modern Bazaar',
      subtitle: 'Trial shelf confirmed for 6 packs',
      tag: 'NEW OUTLET',
      bg: '#4b3b55',
      fg: '#f7f3ec',
      accent: '#ff7a3a',
    },
    {
      title: 'Kisan Wholesale',
      subtitle: 'Bulk order pricing requested',
      tag: 'OPPORTUNITY',
      bg: '#33302b',
      fg: '#ebdbb2',
      accent: '#fe8019',
    },
  ],
  pharma: [
    {
      title: 'Dr. Meera Nair',
      subtitle: 'CardioCare brochure & dosing PDF',
      tag: 'DOCTOR CALL',
      bg: '#2a4d5c',
      fg: '#f7f3ec',
      accent: '#8ec07c',
    },
    {
      title: 'Apollo Care Pharmacy',
      subtitle: 'Low stock alert on 2 starter packs',
      tag: 'RESTOCK',
      bg: '#244638',
      fg: '#f7f3ec',
      accent: '#ff7a3a',
    },
    {
      title: 'City Neuro Clinic',
      subtitle: 'Requested pediatric safety summary',
      tag: 'FOLLOW-UP',
      bg: '#4b3b55',
      fg: '#f7f3ec',
      accent: '#f7d08a',
    },
    {
      title: 'LifeLine Medicos',
      subtitle: 'Batch expiry return check pending',
      tag: 'COMPLAINT',
      bg: '#8a3222',
      fg: '#fffdf8',
      accent: '#ebdbb2',
    },
    {
      title: 'Wellness Hospital',
      subtitle: 'Email-only follow-up after 4 PM',
      tag: 'PREFERENCE',
      bg: '#33302b',
      fg: '#ebdbb2',
      accent: '#fe8019',
    },
    {
      title: 'HealthPlus Hub',
      subtitle: 'Sample drop verified by pharmacist',
      tag: 'COMPLETED',
      bg: '#b87616',
      fg: '#1a1714',
      accent: '#1a1714',
    },
  ],
  insurance: [
    {
      title: 'SafeGuard Auto Yard',
      subtitle: 'Shed B seepage photos & gate pass',
      tag: 'SITE SURVEY',
      bg: '#33302b',
      fg: '#ebdbb2',
      accent: '#ff7a3a',
    },
    {
      title: 'Shree Textiles Unit 2',
      subtitle: 'Signed inventory loss sheet pending',
      tag: 'DOCUMENT',
      bg: '#b87616',
      fg: '#1a1714',
      accent: '#1a1714',
    },
    {
      title: 'Metro Logistics Hub',
      subtitle: 'Fire-exit inspection completed',
      tag: 'VERIFIED',
      bg: '#244638',
      fg: '#f7f3ec',
      accent: '#8ec07c',
    },
    {
      title: 'Apex Cold Storage',
      subtitle: 'Compressor outage timeline flagged',
      tag: 'URGENT',
      bg: '#8a3222',
      fg: '#fffdf8',
      accent: '#f7d08a',
    },
    {
      title: 'Sagar Motors',
      subtitle: 'Preventive monsoon rider pitched',
      tag: 'UPSELL',
      bg: '#2a4d5c',
      fg: '#f7f3ec',
      accent: '#ff7a3a',
    },
    {
      title: 'Navkar Warehouse',
      subtitle: 'Claimant requested email summary',
      tag: 'FOLLOW-UP',
      bg: '#4b3b55',
      fg: '#f7f3ec',
      accent: '#ebdbb2',
    },
  ],
}

function WindowBar({ title }: { title: string }) {
  return (
    <div className="flex items-center justify-between border-b border-[rgba(26,23,20,0.1)] bg-[#ebe5da] px-3.5 py-2.5">
      <div className="flex items-center gap-1.5" aria-hidden="true">
        <span className="h-3 w-3 rounded-full bg-[#ff5f57]" />
        <span className="h-3 w-3 rounded-full bg-[#febc2e]" />
        <span className="h-3 w-3 rounded-full bg-[#28c840]" />
      </div>
      <span className="text-[13px] font-medium text-[#5a5148] truncate px-2">{title}</span>
      <Maximize2 className="h-3.5 w-3.5 text-[#5a5148]/80 shrink-0" aria-hidden="true" />
    </div>
  )
}

export function LandingPage() {
  const { user } = useAuth()
  const [scrolled, setScrolled] = useState(false)
  const [activeSchema, setActiveSchema] = useState<SchemaTab>('visit_info')
  const [activeShelf, setActiveShelf] = useState<ShelfKey>('fmcg')

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  const currentSchema = SCHEMA_TABS.find((t) => t.key === activeSchema) || SCHEMA_TABS[0]
  const currentShelfCards = SHELF_CARDS[activeShelf]

  return (
    <div className="min-h-screen bg-[#f7f3ec] text-[#1a1714] overflow-x-clip">
      {/* Fixed Navbar */}
      <header
        className={`fixed inset-x-0 top-0 z-50 h-[68px] transition-all duration-300 ${
          scrolled ? 'sunao-nav-glass' : 'bg-transparent'
        }`}
      >
        <div className="mx-auto flex h-full w-full max-w-[1180px] items-center justify-between px-6">
          <Link to="/" className="flex items-center gap-2.5 text-[#1a1714]">
            <SunaoMark className="h-7 w-7" color="#1a1714" />
            <span className="font-display text-[26px] font-bold tracking-[-0.01em] leading-none">
              sunao
            </span>
          </Link>

          <nav className="flex items-center gap-5 sm:gap-7">
            <a
              href="#record"
              className="hidden md:inline text-[15px] font-medium text-[#1a1714]/80 hover:text-[#1a1714] transition"
            >
              Record
            </a>
            <a
              href="#structure"
              className="hidden md:inline text-[15px] font-medium text-[#1a1714]/80 hover:text-[#1a1714] transition"
            >
              Structure
            </a>
            <a
              href="#followup"
              className="hidden md:inline text-[15px] font-medium text-[#1a1714]/80 hover:text-[#1a1714] transition"
            >
              Follow up
            </a>
            <a
              href="#workflows"
              className="hidden md:inline text-[15px] font-medium text-[#1a1714]/80 hover:text-[#1a1714] transition"
            >
              Workflows
            </a>
            {user ? (
              <Link to="/" className="sunao-btn-dark !py-2 !px-4 !text-[15px]">
                Open app <ArrowRight className="h-4 w-4" />
              </Link>
            ) : (
              <>
                <Link to="/login" className="sunao-btn-ghost hidden sm:inline-flex !py-2 !px-4 !text-[15px]">
                  Sign in
                </Link>
                <Link to="/register" className="sunao-btn-dark !py-2 !px-4 !text-[15px]">
                  Start free
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>

      {/* HERO — Full-bleed Bauhaus Orange */}
      <section className="sunao-hero-bg relative overflow-hidden pt-[116px] pb-16 sm:pt-[132px] sm:pb-24">
        {/* Giant right-edge translucent brand watermark */}
        <SunaoMark
          className="pointer-events-none absolute -right-24 top-10 h-[540px] w-[540px] opacity-[0.11] hidden lg:block"
          color="#1a1714"
        />

        <div className="relative mx-auto w-full max-w-[1180px] px-6">
          <div className="grid gap-10 lg:grid-cols-12 lg:items-center">
            <div className="lg:col-span-7 space-y-6">
              <div className="sunao-eyebrow">
                <span className="sunao-deva">सुनाओ</span>
                <span>Speak it. Sunao listens.</span>
              </div>

              <h1 className="font-display text-[clamp(40px,3.2vw+18px,68px)] font-semibold leading-[1.06] tracking-[-0.02em] text-[#1a1714]">
                A tool to help field teams <em>record</em> and <em>remember.</em>
              </h1>

              <div className="flex flex-wrap items-center gap-4 pt-1">
                <Link to={user ? '/record' : '/register'} className="sunao-btn-dark !py-4 !px-6 !text-[16px]">
                  <Mic className="h-4 w-4" />
                  {user ? 'Record a visit' : 'Start free workspace'}
                </Link>
                {!user && (
                  <p className="text-[14px] text-[#1a1714]/80">
                    Already on a team?{' '}
                    <Link to="/login" className="font-semibold underline underline-offset-4 text-[#1a1714]">
                      Sign in
                    </Link>
                  </p>
                )}
              </div>
            </div>

            <div className="lg:col-span-5 space-y-6">
              <p className="text-[clamp(18px,0.6vw+13px,21px)] leading-[1.55] tracking-[-0.006em] text-[#1a1714]/90">
                Record a natural voice note in Hindi, English, or Hinglish right after leaving a
                shop. Sunao transcribes the conversation, extracts commitments and pending dues,
                updates customer history, and drafts your follow-up.
              </p>

              <ul className="sunao-diamond-list on-orange text-[15px] text-[#1a1714]/85">
                <li>
                  <span>
                    <strong>Zero typing</strong> — speak naturally with code-switching
                  </span>
                </li>
                <li>
                  <span>
                    <strong>Factual by design</strong> — never fabricates missing dates or amounts
                  </span>
                </li>
                <li>
                  <span>
                    <strong>Review before save</strong> — human approval on every report & message
                  </span>
                </li>
                <li>
                  <span>
                    <strong>Built for managers</strong> — live commitments, overdue & complaints
                  </span>
                </li>
              </ul>
            </div>
          </div>

          {/* 3-Step Callout Strip + Full-Width Product Window */}
          <div className="mt-14 space-y-4">
            <div className="flex flex-wrap items-center gap-x-7 gap-y-2.5 text-[14px] font-medium text-[#1a1714]">
              <span className="inline-flex items-center gap-2">
                <span className="sunao-step-marker">1</span>
                Your Hinglish voice note
              </span>
              <span className="inline-flex items-center gap-2">
                <span className="sunao-step-marker">2</span>
                Structured report extracted by AI
              </span>
              <span className="inline-flex items-center gap-2">
                <span className="sunao-step-marker">3</span>
                Verified commitments & follow-up
              </span>
            </div>

            <div className="sunao-window">
              <WindowBar title="sharma_general_store.visit — sunao.ai" />
              <div className="grid lg:grid-cols-2 divide-y lg:divide-y-0 lg:divide-x divide-[rgba(26,23,20,0.12)] bg-[#fffdf8]">
                {/* Left pane: Transcript */}
                <div className="relative p-6 sm:p-8 space-y-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="sunao-kicker">Voice Transcript</span>
                    <span className="rounded-full bg-[#1a1714]/8 px-2.5 py-0.5 font-mono text-[11px] text-[#5a5148]">
                      Hinglish · Deepgram Nova-3
                    </span>
                  </div>
                  <div className="relative pl-9">
                    <span className="sunao-step-marker absolute left-0 top-1">1</span>
                    <p className="font-display text-[22px] sm:text-[24px] leading-[1.45] text-[#1a1714]">
                      “Aaj Sharma General Store visit kiya. Shopkeeper ne bola ki last order ka
                      payment pending hai. Maine unko bataya ki payment{' '}
                      <mark className="rounded bg-[#ff7a3a]/25 px-1 text-[#1a1714]">
                        kal tak clear ho jayega
                      </mark>
                      . Unhone{' '}
                      <mark className="rounded bg-[#ff7a3a]/25 px-1 text-[#1a1714]">
                        20 cartons
                      </mark>{' '}
                      ka next order confirm kiya hai, delivery{' '}
                      <mark className="rounded bg-[#ff7a3a]/25 px-1 text-[#1a1714]">
                        Friday tak chahiye
                      </mark>
                      .”
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2 pt-2">
                    <span className="sunao-did-pill">confidence · 94%</span>
                    <span className="rounded-full bg-[#f7f3ec] border border-[rgba(26,23,20,0.12)] px-3 py-1 font-mono text-[12px] text-[#5a5148]">
                      raw_text preserved
                    </span>
                  </div>
                </div>

                {/* Right pane: AI Report */}
                <div className="relative p-6 sm:p-8 space-y-5 bg-[#faf6ef]">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="font-display text-[20px] font-semibold text-[#1a1714]">
                        Structured Visit Report
                      </p>
                      <p className="text-[13px] text-[#5a5148]">
                        Strict JSON schema · Review before committing
                      </p>
                    </div>
                    <span className="sunao-step-marker">2</span>
                  </div>

                  <div className="space-y-3 border-l-2 border-[#d95314] pl-4">
                    <div className="rounded-xl bg-[#fffdf8] p-3.5 border border-[rgba(26,23,20,0.12)]">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#cc241d]">
                        Pending Warning
                      </p>
                      <p className="mt-1 text-[14px] text-[#1a1714]">
                        Last order payment pending — amount marked <strong>Not provided</strong>.
                      </p>
                    </div>
                    <div className="rounded-xl bg-[#fffdf8] p-3.5 border border-[rgba(26,23,20,0.12)]">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#427b58]">
                        Customer Commitment
                      </p>
                      <p className="mt-1 text-[14px] text-[#1a1714]">
                        Order confirmed: <strong>20 cartons</strong> · Delivery due{' '}
                        <strong>Friday</strong>.
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-2 pt-1">
                    <span className="inline-flex items-center gap-2 text-[13px] font-medium text-[#2e2a27]">
                      <span className="sunao-step-marker">3</span>
                      Follow-up draft ready (awaiting approval)
                    </span>
                    <span className="sunao-did-pill">whatsapp · hinglish</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 01 · RECORD */}
      <section id="record" className="py-24 sm:py-32">
        <div className="mx-auto w-full max-w-[1180px] px-6 grid gap-12 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-5 space-y-6">
            <p className="sunao-kicker">01 · Record</p>
            <h2 className="font-display text-[clamp(30px,2vw+16px,48px)] font-semibold leading-[1.06] tracking-[-0.02em] text-[#1a1714]">
              Every word, sharp in Hinglish.
            </h2>
            <p className="text-[18px] leading-[1.6] text-[#2e2a27]">
              Record right from your phone browser walking out of a shop, or upload existing voice
              notes. Sunao handles code-switching between Hindi and English without forcing you
              to pause or translate.
            </p>
            <ul className="sunao-diamond-list text-[16px] leading-[1.5] text-[#2e2a27]">
              <li>Start, pause, resume, playback, and re-record in one tap.</li>
              <li>Unclear or noisy segments are flagged — never silently guessed.</li>
              <li>Original raw transcripts stay immutable for audit compliance.</li>
            </ul>
            <div className="border-t border-[rgba(26,23,20,0.15)] pt-4 flex flex-wrap items-baseline gap-x-4 gap-y-2 text-[13px]">
              <span className="text-[11px] font-semibold tracking-[0.1em] uppercase text-[#5a5148]">
                Formats
              </span>
              <span className="font-mono text-[#2e2a27]">
                .webm &nbsp;.wav &nbsp;.mp3 &nbsp;.m4a &nbsp;.ogg &nbsp;.opus &nbsp;.flac &nbsp;.aac
              </span>
            </div>
          </div>

          <div className="lg:col-span-7 grid gap-5 sm:grid-cols-2">
            <div className="sunao-window">
              <WindowBar title="mobile_capture.webm" />
              <div className="p-6 text-center space-y-5 bg-[#fffdf8]">
                <span className="inline-flex items-center gap-2 rounded-full bg-[#ff7a3a]/15 px-3 py-1 text-[12px] font-semibold text-[#d95314]">
                  <span className="h-2 w-2 rounded-full bg-[#d95314] animate-pulse" />
                  Recording · Hinglish
                </span>
                <p className="font-mono text-[40px] font-medium tracking-tight text-[#1a1714]">
                  00:34
                </p>
                <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-[#1a1714] text-[#ff7a3a] shadow-md">
                  <Mic className="h-7 w-7" />
                </div>
                <p className="text-[13px] text-[#5a5148]">
                  Tap stop to save securely & transcribe with Deepgram Nova-3.
                </p>
              </div>
            </div>

            <div className="sunao-window">
              <WindowBar title="transcript_review.txt" />
              <div className="p-6 space-y-4 bg-[#fffdf8]">
                <div className="flex items-center justify-between text-[12px]">
                  <span className="font-semibold text-[#1a1714]">Detected Language</span>
                  <span className="sunao-did-pill">Hinglish</span>
                </div>
                <p className="text-[14px] leading-[1.6] text-[#2e2a27] rounded-xl bg-[#f7f3ec] p-3.5 border border-[rgba(26,23,20,0.1)]">
                  “Last order ka payment pending hai. Maine unko bataya kal tak clear ho jayega.
                  20 cartons confirm, Friday tak delivery.”
                </p>
                <div className="rounded-xl bg-[#fff4e6] border border-[#d95314]/30 p-3 text-[12px] text-[#5a5148]">
                  <strong className="text-[#d95314]">Clarification requested:</strong> Exact
                  pending payment amount & SKU mix were not mentioned.
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 02 · STRUCTURE */}
      <section id="structure" className="py-24 sm:py-32 border-t border-[rgba(26,23,20,0.08)]">
        <div className="mx-auto w-full max-w-[1180px] px-6 grid gap-12 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-7 order-2 lg:order-1">
            <div className="sunao-window">
              <WindowBar title="sharma_general_store.report" />
              <div className="p-6 sm:p-8 bg-[#fffdf8] space-y-6">
                <div>
                  <h3 className="font-display text-[28px] font-semibold text-[#1a1714] leading-tight">
                    Sharma General Store
                  </h3>
                  <p className="mt-1 text-[14px] text-[#5a5148]">
                    Sales Visit · Sector 18, Noida · Executive: Ravi Verma
                  </p>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="rounded-xl bg-[#f7f3ec] p-4 border border-[rgba(26,23,20,0.1)]">
                    <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#427b58]">
                      Customer Commitment
                    </p>
                    <p className="mt-1.5 text-[15px] font-semibold text-[#1a1714]">
                      20 cartons confirmed
                    </p>
                    <p className="text-[13px] text-[#5a5148]">Delivery requested by Friday</p>
                  </div>
                  <div className="rounded-xl bg-[#fdf0ee] p-4 border border-[#cc241d]/25">
                    <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#cc241d]">
                      Important Warning
                    </p>
                    <p className="mt-1.5 text-[15px] font-semibold text-[#1a1714]">
                      Pending payment
                    </p>
                    <p className="text-[13px] text-[#5a5148]">Amount: Not provided</p>
                  </div>
                </div>

                <div className="border-t border-[rgba(26,23,20,0.12)] pt-4 space-y-2.5">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#5a5148]">
                    Extracted Action Items
                  </p>
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[rgba(26,23,20,0.12)] px-3.5 py-2.5 text-[14px]">
                    <span>Verify payment clearance with finance</span>
                    <span className="rounded-full bg-[#cc241d]/10 px-2.5 py-0.5 font-mono text-[11px] text-[#cc241d]">
                      urgent · kal tak
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[rgba(26,23,20,0.12)] px-3.5 py-2.5 text-[14px]">
                    <span>Confirm SKU mix & schedule dispatch</span>
                    <span className="rounded-full bg-[#d79921]/15 px-2.5 py-0.5 font-mono text-[11px] text-[#8a5d00]">
                      high · Friday
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="lg:col-span-5 order-1 lg:order-2 space-y-5">
            <p className="sunao-kicker">02 · Structure</p>
            <h2 className="font-display text-[clamp(30px,2vw+16px,48px)] font-semibold leading-[1.06] tracking-[-0.02em] text-[#1a1714]">
              Reports that write themselves.
            </h2>
            <p className="text-[18px] leading-[1.6] text-[#2e2a27]">
              Sunao converts unstructured speech into an 8-section business report validated
              against a strict JSON schema — separating confirmed facts from inferred actions.
            </p>

            {/* 2x2 Interactive Selectable Cards matching Kaho's Diagram Cards */}
            <div className="grid grid-cols-2 gap-3 pt-1">
              {SCHEMA_TABS.map((tab) => {
                const active = tab.key === activeSchema
                return (
                  <button
                    key={tab.key}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setActiveSchema(tab.key)}
                    className={`rounded-[12px] bg-[#fffdf8] px-4 py-3 text-left transition ${
                      active
                        ? 'shadow-[inset_0_0_0_2px_#d95314]'
                        : 'shadow-[inset_0_0_0_1.5px_rgba(26,23,20,0.15)] hover:shadow-[inset_0_0_0_1.5px_rgba(26,23,20,0.35)]'
                    }`}
                  >
                    <p className="text-[14px] font-semibold text-[#1a1714]">{tab.title}</p>
                    <p className="mt-0.5 text-[12px] leading-[1.35] text-[#5a5148]">
                      {tab.caption}
                    </p>
                  </button>
                )
              })}
            </div>

            {/* Gruvbox Dark Code / JSON Card */}
            <div className="sunao-source-card">
              <div className="text-[#bdae93]">&#123;</div>
              {currentSchema.lines.map((line, i) => (
                <div key={line.k} className="pl-4 whitespace-nowrap">
                  <span className="text-[#fe8019]">{line.k}</span>
                  <span className="text-[#bdae93]">: </span>
                  <span className="text-[#8ec07c]">{line.v}</span>
                  {i < currentSchema.lines.length - 1 && (
                    <span className="text-[#bdae93]">,</span>
                  )}
                </div>
              ))}
              <div className="text-[#bdae93]">&#125;</div>
            </div>
          </div>
        </div>
      </section>

      {/* 03 · FOLLOW UP */}
      <section id="followup" className="py-24 sm:py-32 border-t border-[rgba(26,23,20,0.08)]">
        <div className="mx-auto w-full max-w-[1180px] px-6 grid gap-12 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-5 space-y-6">
            <p className="sunao-kicker">03 · Follow up</p>
            <h2 className="font-display text-[clamp(30px,2vw+16px,48px)] font-semibold leading-[1.06] tracking-[-0.02em] text-[#1a1714]">
              Personalized, never auto-sent.
            </h2>
            <p className="text-[18px] leading-[1.6] text-[#2e2a27]">
              Draft polite WhatsApp, SMS, or Email messages in English, Hindi, or Hinglish straight
              from the confirmed report. Edit, copy, and explicitly approve before sharing.
            </p>
            <div className="rounded-[12px] border border-[rgba(26,23,20,0.18)] bg-[#fffdf8] px-4 py-3 text-[15px] text-[#2e2a27]">
              “Namaste Sharma Ji, 20 cartons ka order note kar liya hai. Friday tak delivery
              coordinate kar denge.”
            </div>
            <ul className="sunao-diamond-list text-[16px] leading-[1.5] text-[#2e2a27]">
              <li>Switch tone between friendly and professional in one click.</li>
              <li>Copy tracking & explicit human authorization recorded in the audit log.</li>
            </ul>
          </div>

          <div className="lg:col-span-7">
            <div className="sunao-window">
              <WindowBar title="Follow-up Draft — WhatsApp · Hinglish" />
              <div className="p-6 sm:p-8 bg-[#fffdf8] space-y-5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="sunao-did-pill">whatsapp</span>
                  <span className="rounded-full bg-[#f7f3ec] border border-[rgba(26,23,20,0.14)] px-3 py-1 font-mono text-[12px] text-[#2e2a27]">
                    hinglish
                  </span>
                  <span className="rounded-full bg-[#f7f3ec] border border-[rgba(26,23,20,0.14)] px-3 py-1 font-mono text-[12px] text-[#2e2a27]">
                    friendly
                  </span>
                </div>

                <div className="rounded-xl bg-[#f7f3ec] p-5 border-l-2 border-[#d95314] text-[15px] leading-[1.7] text-[#1a1714] whitespace-pre-line">
                  {`Namaste Sharma Ji,

Aaj ki meeting ke liye dhanyavaad. Aapka 20 cartons ka order confirm note kar liya hai, aur hum Friday tak delivery coordinate karenge.

Pending payment update bhi kal tak share kar denge.

Thank you!`}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                  <span className="inline-flex items-center gap-2 text-[13px] font-medium text-[#427b58]">
                    <ShieldCheck className="h-4 w-4" /> Approved manually by Ravi Verma
                  </span>
                  <span className="inline-flex items-center gap-1.5 rounded-[10px] bg-[#1a1714] px-3.5 py-2 text-[13px] font-semibold text-[#fffdf8]">
                    <Check className="h-3.5 w-3.5" /> Copy to WhatsApp
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* DARK WORKFLOWS SHOWCASE (matching Kaho's #library band) */}
      <section
        id="workflows"
        className="dark-surface relative overflow-hidden bg-[#1b1916] py-24 sm:py-32 text-[#ebdbb2]"
      >
        <div className="mx-auto w-full max-w-[1180px] px-6 text-center space-y-5">
          <p className="text-[12px] font-semibold tracking-[0.1em] uppercase text-[#ff7a3a]">
            Workflows
          </p>
          <h2 className="font-display text-[clamp(32px,2.2vw+18px,52px)] font-semibold leading-[1.06] tracking-[-0.02em] text-[#ebdbb2]">
            Ready for every field team.
          </h2>
          <p className="mx-auto max-w-[580px] text-[17px] leading-[1.6] text-[#bdae93]">
            Whether you sell FMCG cartons, detail clinical brochures to doctors, or inspect
            insurance sites — Sunao captures every promise and escalates overdue items to managers.
          </p>

          <div className="flex flex-wrap items-center justify-center gap-2.5 pt-2">
            {(
              [
                ['fmcg', 'FMCG Sales'],
                ['pharma', 'Pharma Reps'],
                ['insurance', 'Insurance Surveyors'],
              ] as const
            ).map(([key, label]) => {
              const active = key === activeShelf
              return (
                <button
                  key={key}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setActiveShelf(key)}
                  className={`rounded-[12px] px-4 py-2 text-[15px] font-semibold transition ${
                    active
                      ? 'bg-[#33302b] text-[#ebdbb2] shadow-[inset_0_0_0_2px_#ff7a3a]'
                      : 'bg-[#262320] text-[#ebdbb2]/85 shadow-[inset_0_0_0_1.5px_rgba(235,219,178,0.14)] hover:bg-[#33302b] hover:shadow-[inset_0_0_0_1.5px_rgba(235,219,178,0.32)]'
                  }`}
                >
                  {label}
                </button>
              )
            })}
          </div>
        </div>

        {/* Tilted Editorial Card Marquee */}
        <div className="relative mt-14 overflow-hidden py-4">
          <div className="pointer-events-none absolute inset-y-0 left-0 z-10 w-20 bg-gradient-to-r from-[#1b1916] to-transparent" />
          <div className="pointer-events-none absolute inset-y-0 right-0 z-10 w-20 bg-gradient-to-l from-[#1b1916] to-transparent" />
          <div className="sunao-marquee -rotate-[2deg] gap-5 px-4">
            {[...currentShelfCards, ...currentShelfCards].map((card, idx) => (
              <div
                key={`${activeShelf}-${idx}`}
                style={{ backgroundColor: card.bg, color: card.fg }}
                className="flex h-[240px] w-[205px] shrink-0 flex-col justify-between rounded-[14px] p-5 shadow-[0_16px_38px_rgba(0,0,0,0.38)] border border-white/10"
              >
                <span
                  className="text-[10px] font-semibold tracking-[0.14em] uppercase"
                  style={{ color: card.accent }}
                >
                  {card.tag}
                </span>
                <div>
                  <h3 className="font-display text-[23px] font-semibold leading-[1.15]">
                    {card.title}
                  </h3>
                  <p className="mt-2 text-[13px] leading-[1.45] opacity-85">{card.subtitle}</p>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="mx-auto mt-10 max-w-[1180px] px-6 text-center space-y-3">
          <p className="text-[14px] text-[#bdae93]">
            All seeded samples in the demo workspace are clearly labeled so you can explore
            executive and manager dashboards immediately.
          </p>
          <Link
            to={user ? '/' : '/login'}
            className="inline-block text-[15px] font-medium text-[#ebdbb2] border-b border-[#ebdbb2]/40 pb-0.5 hover:border-[#ff7a3a] hover:text-[#ff7a3a] transition"
          >
            Open web workspace →
          </Link>
        </div>
      </section>

      {/* SPEAK SECTION */}
      <section className="py-24 sm:py-32">
        <div className="mx-auto w-full max-w-[1180px] px-6 grid gap-12 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-5 space-y-6">
            <p className="sunao-kicker">Speak</p>
            <h2 className="font-display text-[clamp(30px,2vw+16px,48px)] font-semibold leading-[1.06] tracking-[-0.02em] text-[#1a1714]">
              Just say what happened.
            </h2>
            <p className="text-[18px] leading-[1.6] text-[#2e2a27]">
              Sunao means “tell me” in Hindi. Open the app after any visit and talk the way you
              would to your manager. Sunao matches the customer, separates promises, and shows you
              everything it heard.
            </p>
            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <span className="sunao-kbd">Open</span>
              <span className="sunao-kbd">Tap Mic</span>
              <span className="sunao-kbd min-w-[110px]">Speak</span>
              <span className="text-[14px] text-[#5a5148]">and review</span>
            </div>
          </div>

          <div className="lg:col-span-7 space-y-3.5">
            <div className="sunao-utterance">
              <span className="sunao-utterance-quote">
                20 cartons ka next order confirm kiya, delivery Friday tak chahiye.
              </span>
              <span className="sunao-did-pill">commitment · 20 cartons</span>
            </div>
            <div className="sunao-utterance">
              <span className="sunao-utterance-quote">
                Last order ka payment pending hai, kal tak update dunga.
              </span>
              <span className="sunao-did-pill">warning · payment_pending</span>
            </div>
            <div className="sunao-utterance">
              <span className="sunao-utterance-quote">
                Sharma Ji ko friendly Hinglish WhatsApp draft bana do.
              </span>
              <span className="sunao-did-pill">follow_up · whatsapp_draft</span>
            </div>
          </div>
        </div>
      </section>

      {/* CLOSER CTA — Full-bleed Bauhaus Orange with giant Devanagari सुनाओ watermark */}
      <section className="sunao-hero-bg relative overflow-hidden py-28 sm:py-36 text-center">
        <span
          aria-hidden="true"
          className="pointer-events-none select-none font-display font-bold text-[#1a1714]/[0.1] absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 whitespace-nowrap text-[clamp(140px,22vw,300px)] leading-none"
        >
          सुनाओ
        </span>

        <div className="relative mx-auto max-w-[820px] px-6 space-y-6">
          <h2 className="font-display text-[clamp(38px,3.2vw+18px,68px)] font-semibold leading-[1.06] tracking-[-0.02em] text-[#1a1714]">
            Record. Structure. Track. Speak it.
          </h2>
          <p className="text-[18px] text-[#1a1714]/88">
            Sunao runs in mobile and desktop browsers — built for <strong>sunao.ai</strong>.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-4 pt-2">
            <Link to={user ? '/record' : '/register'} className="sunao-btn-dark !py-4 !px-7 !text-[16px]">
              <Mic className="h-4 w-4" />
              {user ? 'Go to Record Visit' : 'Create free workspace'}
            </Link>
          </div>
          {!user && (
            <p className="text-[14px] text-[#1a1714]/80">
              Existing member?{' '}
              <Link to="/login" className="font-semibold underline underline-offset-4 text-[#1a1714]">
                Sign in
              </Link>
            </p>
          )}

          <div className="flex flex-wrap items-center justify-center gap-x-6 gap-y-2 pt-3 text-[14px] text-[#1a1714]/80">
            <span>◆ <strong>Hindi, English & Hinglish</strong></span>
            <span>◆ <strong>Multi-tenant RBAC</strong></span>
            <span>◆ <strong>Strict JSON validation</strong></span>
            <span>◆ <strong>Full audit trail</strong></span>
          </div>
        </div>
      </section>

      {/* FOOTER — Deep Ink */}
      <footer className="dark-surface bg-[#1a1714] py-12 text-[#ebdbb2]">
        <div className="mx-auto flex w-full max-w-[1180px] flex-wrap items-center justify-between gap-6 px-6">
          <div className="flex flex-wrap items-baseline gap-3">
            <span className="font-display text-[20px] font-semibold text-[#ebdbb2]">sunao.ai</span>
            <span className="text-[14px] text-[#bdae93]">
              A tool to help field teams record and remember.
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-6 text-[14px]">
            <Link
              to="/login"
              className="border-b border-[#ebdbb2]/35 pb-0.5 hover:border-[#ff7a3a] hover:text-[#ff7a3a] transition"
            >
              Sign in
            </Link>
            <Link
              to="/register"
              className="border-b border-[#ebdbb2]/35 pb-0.5 hover:border-[#ff7a3a] hover:text-[#ff7a3a] transition"
            >
              Create workspace
            </Link>
            <a
              href="#record"
              className="border-b border-[#ebdbb2]/35 pb-0.5 hover:border-[#ff7a3a] hover:text-[#ff7a3a] transition"
            >
              Voice Capture
            </a>
            <a
              href="#structure"
              className="border-b border-[#ebdbb2]/35 pb-0.5 hover:border-[#ff7a3a] hover:text-[#ff7a3a] transition"
            >
              Structured Reports
            </a>
            <a
              href="#workflows"
              className="border-b border-[#ebdbb2]/35 pb-0.5 hover:border-[#ff7a3a] hover:text-[#ff7a3a] transition"
            >
              Workflows
            </a>
          </div>
        </div>
      </footer>
    </div>
  )
}
