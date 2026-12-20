# Sunao AI (`sunao.ai`) — Voice-Powered Field Visit Reporting Platform

Sunao AI converts natural **Hindi, English, and mixed Hinglish** field-visit voice notes into validated, structured business reports, cross-visit reconciliation proposals, trackable commitments, action items, personalized follow-up drafts, and manager analytics.

> **Core Concept:** *"Employees speak. Sunao understands. Business operations get updated — with human confirmation."*

---

## Original Problem Statement

FMCG sales reps, pharmaceutical representatives, and insurance surveyors visit many shops and sites daily but rarely submit complete structured reports. Managers lack timely visibility into discussions, promises, pending payments, orders, complaints, and next steps.

Sunao AI solves this by:
1. Accepting natural voice notes in Hindi, English, Devanagari, Roman Hindi, or code-switched Hinglish.
2. Transcribing and highlighting uncertain/low-confidence critical numbers, dates, units, and negations.
3. Extracting structured visit reports with dynamic industry-specific templates (FMCG, Pharma, Insurance).
4. Proposing cross-visit reconciliation updates against prior open commitments and tasks (confirmed by humans).
5. Drafting contextual WhatsApp, SMS, and Email follow-ups (never auto-sent).
6. Measuring real reporting effort reduction against a measured manual baseline.

---

## Architecture & Technology Stack

| Layer | Technology |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS v4, React Router v6, Recharts, Lucide Icons, browser `MediaRecorder` + IndexedDB offline queue |
| **Backend** | Python, FastAPI, Uvicorn (`:8001` dev), Pydantic v2, FastAPI `BackgroundTasks` |
| **Database** | SQLAlchemy 2.0 + Alembic (`0001_initial_schema`, `0002_sunao_upgrades`) — SQLite local dev, PostgreSQL (`psycopg` v3) production |
| **STT** | Deepgram `nova-3` (`language=multi`, `language_hint=hi/en`, `numerals=true`, `diarize=true`, word-level critical token flags) or OpenAI `gpt-4o-transcribe` / `whisper-1` |
| **LLM** | OpenAI Structured Outputs (`strict: true`) or any OpenAI-compatible endpoint (`LLM_PROVIDER=compatible`, e.g., Google AI Studio Gemini, Groq, OpenRouter, Ollama) |
| **Security** | `bcrypt`, `PyJWT` access/refresh tokens, multi-tenant `organization_id` isolation, RBAC (`admin` / `manager` / `field_executive`), sliding-window rate limits, magic-byte upload checks, audit logs |

---

## Database Schema (16 Multi-Tenant Tables)

1. `organizations` (includes `is_demo`, retention policies, optional `manual_baseline_minutes`)
2. `teams`
3. `users`
4. `customers` (includes `normalized_name`, `last_visited_at`)
5. `customer_locations`
6. `visit_records` (lifecycle: `draft` → `processing` → `needs_review` → `confirmed` / `failed`, duplicate detection)
7. `audio_recordings` (SHA-256 hash, MIME/magic-byte check, retention expiry)
8. `transcriptions` (immutable `raw_text`, editable `edited_text`, confidence & uncertain segment flags)
9. `ai_reports` (backward-compatible v1.0 / v2.0 JSON, `source_mode`, `quality_check_json`, `clarification_answers_json`)
10. `action_items` (deduplicated upsert on re-confirm; preserves `in_progress`/`completed`)
11. `commitments` (employee vs customer promises, payment/delivery/order/visit/document/service)
12. `follow_up_messages` (draft → copied → authorized → sent_manually; never auto-sent)
13. `notifications`
14. `audit_logs` (immutable before/after trail for logins, uploads, edits, confirmations, reconciliations, baselines)
15. `manager_chat_sessions`
16. `manager_chat_messages`

---

## Supported Industry Templates (Dynamic, Voice-First)

All visit categories share a common report structure (`orders[]`, `payment_details[]`, `commitments_made[]`, `action_items[]`, `follow_up`, `important_warnings`, `evidence_quotes[]`), plus category-specific optional sections shown dynamically:

- **FMCG Retail (`sales_visit`, `collection`, `follow_up`, `complaint`):** stock availability, collections received, damaged/returned items, competitor activity, shelf visibility, promotional needs.
- **Pharmaceutical (`doctor_call`):** doctor/pharmacy/hospital name, products discussed, samples discussed/provided, availability, stock requirements, feedback, business inquiries, requested info. *(Business-only — no medical/prescription advice, no patient PII.)*
- **Insurance Site Inspection (`inspection`):** site/property, claim/policy reference, inspection purpose, observed damage, reported incident, documents received/pending, evidence references, verification requirements, and explicit `observation_basis` (`reported` vs `independently_verified` — never a final claim decision).

---

## Cross-Visit Record Reconciliation

When a customer is linked on a visit report, Sunao checks prior open commitments and tasks strictly within the same `(organization_id, customer_id)` via:
- `GET /api/v1/visits/{visit_id}/reconciliation-proposals` (read-only)
- `POST /api/v1/visits/{visit_id}/reconciliation-apply` (atomic, human-confirmed apply with `AuditLog` before/after snapshots)

Handles deterministically:
- **Partial payments** (e.g., ₹5,000 pending → ₹2,000 paid → ₹3,000 remaining, preserving original amount in description & updating linked task deadline).
- **Full clearance** (marks commitment & related collection task completed).
- **Order delivery fulfillment** & **deadline rescheduling** & **cancelled commitments**.
- **Ambiguous match safety** (multiple open commitments of the same type are flagged for manual review — never auto-merged).

---

## Offline-First Recording Queue

On `/record`, audio recordings are saved locally in browser **IndexedDB** (`sunao_offline_queue_v1`) scoped strictly to `(organizationId, userId)` when offline or if a network error interrupts upload:
- Clear statuses: *Saved locally · Pending upload*, *Uploading*, *Failed (retry)*.
- Removed locally **only after HTTP 2xx server acknowledgement**.
- Auto-syncs when connectivity returns, plus manual **Sync Now** and per-item retry.
- Offline capture does **not** mean offline AI processing — transcription & structured extraction require connectivity.

---

## Reporting Effort Metrics & CRM-Ready Exports

- `GET /api/v1/analytics/effort-metrics` — real measured voice duration, AI processing time, employee review time, total elapsed Sunao minutes, and sample sizes.
- `PUT /api/v1/analytics/effort-baseline` *(Manager/Admin)* — saves a measured manual reporting baseline. Time Saved & % Saved are computed **only** when a valid positive baseline exists.
- `GET /api/v1/exports/visits?format=csv|json&confirmed_only=true` — tenant-scoped, RBAC-protected CSV/JSON export containing reports, orders, payments, industry details, tasks, commitments, and follow-ups. *(No external CRM is claimed connected; a minimal `CRMAdapter` Protocol defines the future hook.)*

---

## Environment Configuration

Copy `backend/.env.example` to `backend/.env` (never commit `.env` or `.env.backup`):

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Random JWT signing secret (≥32 chars in production) |
| `DATABASE_URL` | PostgreSQL URI (`postgresql+psycopg://...`) or SQLite (`sqlite:///./data/fieldvoice_dev.db`) |
| `STT_PROVIDER` | `auto` (prefers Deepgram), `deepgram`, or `openai` |
| `DEEPGRAM_API_KEY` | Deepgram API key for `nova-3` Hinglish transcription |
| `LLM_PROVIDER` | `auto`, `openai`, or `compatible` |
| `LLM_BASE_URL` | OpenAI-compatible base URL (e.g., `https://generativelanguage.googleapis.com/v1beta/openai/`) |
| `LLM_API_KEY` | Provider key (e.g., Google AI Studio Gemini key) |
| `LLM_MODEL` | Model name (e.g., `gemini-3.5-flash-lite` or `gemini-3.8-flash`) |
| `OPENAI_API_KEY` | Optional OpenAI key for STT fallback and/or strict structured outputs |

---

## Quick Start (Local Development — Windows PowerShell)

### 1. Backend (Port `8001`)
```powershell
cd "d:\Sunao AI\backend"
$env:PYTHONPATH=""
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8001
```

### 2. Frontend (Port `5173`, proxies `/api` → `http://127.0.0.1:8001`)
```powershell
cd "d:\Sunao AI\frontend"
npm run dev
```

### 3. Hackathon Demo Sandbox
Click **Demo Manager** or **Demo Executive** on `/login` to enter the isolated `sunao-hackathon-demo` workspace (`is_demo=True`, 5 employees, 22 customers, realistic visits, orders, overdue payments, and AI insights). `POST /api/v1/demo/reset` strictly rejects non-demo organizations (`403`).

---

## Running Tests

```powershell
# Backend (pytest — mocked AI providers for deterministic CI/local runs)
cd "d:\Sunao AI\backend"
$env:PYTHONPATH=""
.\.venv\Scripts\python.exe -m pytest -v

# Frontend
cd "d:\Sunao AI\frontend"
npm run typecheck
npm run test
npm run build
```

---

## Security & Cleanup

- `.gitignore` and `.dockerignore` exclude `.env`, `.env.backup`, `.venv`, `node_modules`, `backend/data`, `*.db`, caches, and build outputs.
- API keys are never exposed to frontend bundles or logged.
- Audio downloads require JWT authentication and tenant authorization.
- Messages are strictly drafts until explicitly authorized by a user; Sunao never auto-sends WhatsApp, SMS, or Email.

---

## Known Limitations & Honesty Notes

- Live STT/LLM execution requires valid provider keys in `backend/.env` and internet connectivity. Automated unit/integration tests use mocked AI clients — verify live provider responses separately in the UI (**Settings** shows live STT/LLM configuration status).
- `MediaRecorder` requires HTTPS on non-localhost mobile origins (e.g., via Cloudflare Tunnel or TLS reverse proxy).
- Rate limiting is in-memory per backend worker; use Redis for multi-instance production deployments.
- No external CRM (Salesforce, HubSpot, Zoho) is connected by default; CSV/JSON export is active and ready.
