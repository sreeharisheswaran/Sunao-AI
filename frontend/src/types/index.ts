export type UserRole = 'admin' | 'manager' | 'field_executive'
export type LanguagePref = 'english' | 'hindi' | 'hinglish'
export type ConfidenceLevel = 'confirmed' | 'inferred'
export type PriorityLevel = 'low' | 'medium' | 'high' | 'urgent'
export type ChannelType = 'whatsapp' | 'sms' | 'email'

export interface UserSummary {
  id: string
  organization_id: string
  team_id: string | null
  email: string
  full_name: string
  role: UserRole
  phone: string | null
  preferred_language: string
  is_active: boolean
  last_login_at: string | null
  created_at: string
}

export interface AuthResponse {
  access_token: string
  refresh_token: string
  token_type: string
  user: UserSummary
  organization_name: string
  is_demo?: boolean
  ai_configured: boolean
}

export interface AIStatus {
  ai_configured: boolean
  stt_configured: boolean
  llm_configured: boolean
  provider: string
  stt_provider: string
  llm_provider: string
  transcription_model: string
  report_model: string
  followup_model: string
  missing_env_vars: string[]
  max_audio_file_mb: number
  max_audio_duration_seconds: number
  demo_seed_hints: boolean
  message: string
}

export interface Organization {
  id: string
  name: string
  slug: string
  industry: string
  audio_retention_days: number
  transcript_retention_days: number
  created_at: string
}

export interface Team {
  id: string
  organization_id: string
  name: string
  region: string
  manager_id: string | null
  created_at: string
}

export interface CustomerLocation {
  id: string
  customer_id: string
  label: string
  address: string
  city: string | null
  state: string | null
  postal_code: string | null
  latitude: number | null
  longitude: number | null
  is_primary: boolean
  created_at: string
}

export interface Customer {
  id: string
  organization_id: string
  team_id: string | null
  assigned_executive_id: string | null
  name: string
  customer_type: string
  contact_person: string | null
  phone: string | null
  email: string | null
  address: string | null
  city: string | null
  notes: string | null
  locations: CustomerLocation[]
  created_at: string
  updated_at: string
  visit_count: number
  open_commitments_count: number
}

export interface CustomerMatchCandidate {
  customer_id: string
  name: string
  customer_type: string
  city: string | null
  contact_person: string | null
  similarity_score: number
  match_reason: string
}

export interface CustomerMatchResponse {
  query: string
  exact_match: boolean
  candidates: CustomerMatchCandidate[]
  suggest_create_new: boolean
}

export interface CommitmentItemSchema {
  owner_type: 'employee' | 'customer'
  commitment_type: 'payment' | 'delivery' | 'order' | 'visit' | 'document' | 'service' | 'other'
  description: string
  amount_or_quantity: string
  due_date_iso: string | null
  due_date_raw: string
  confidence: ConfidenceLevel
  status?: 'pending' | 'fulfilled' | 'partial' | 'rescheduled' | 'cancelled'
}

export interface ActionItemSchema {
  title: string
  description: string
  responsible_person: string
  responsible_role: 'employee' | 'customer' | 'manager' | 'other'
  due_date_iso: string | null
  due_date_raw: string
  priority: PriorityLevel
  confidence: ConfidenceLevel
  dependencies?: string
}

export interface EvidenceQuoteSchema {
  field: string
  quote: string
  support_type: 'explicit' | 'inferred' | 'uncertain'
}

export interface FMCGDetailsSchema {
  stock_availability: string
  collections_received: string
  damaged_or_returned: string[]
  competitor_activity: string[]
  shelf_visibility: string
  promotional_requirements: string[]
}

export interface PharmaDetailsSchema {
  facility_or_doctor: string
  products_discussed: string[]
  samples_discussed_or_provided: string[]
  product_availability: string
  stock_requirements: string[]
  product_feedback: string
  business_inquiries: string[]
  requested_information: string[]
}

export interface InsuranceDetailsSchema {
  site_or_property: string
  claim_or_policy_ref: string
  inspection_purpose: string
  observed_damage: string[]
  reported_incident: string
  documents_received: string[]
  documents_pending: string[]
  evidence_references: string[]
  verification_requirements: string[]
  observation_basis: 'reported' | 'independently_verified' | 'mixed' | 'not_provided'
}

export interface IndustryDetailsSchema {
  fmcg?: FMCGDetailsSchema | null
  pharma?: PharmaDetailsSchema | null
  insurance?: InsuranceDetailsSchema | null
}

export interface UncertainItem {
  phrase: string
  reason: string
  clarification_question: string
}

export interface OrderItemSchema {
  product: string
  quantity: string
  estimated_value: string
  status: 'confirmed' | 'tentative' | 'pending' | 'cancelled' | 'not_provided'
  delivery_deadline_iso: string | null
  delivery_deadline_raw: string
  confidence: ConfidenceLevel
}

export interface PaymentDetailSchema {
  amount: string
  status: 'pending' | 'promised' | 'received' | 'overdue' | 'not_provided'
  expected_date_iso: string | null
  expected_date_raw: string
  notes: string
  confidence: ConfidenceLevel
}

export interface QualityCheckItem {
  key: string
  label: string
  passed: boolean
  severity: 'critical' | 'warning' | 'info'
  message: string
}

export interface QualityClarificationQuestion {
  id: string
  field: string
  phrase: string
  reason: string
  question: string
  severity: 'critical' | 'warning' | 'info'
  answered: boolean
  answer: string
}

export interface ReportQualityCheck {
  score: number
  status: 'ready' | 'needs_clarification' | 'incomplete'
  checks: QualityCheckItem[]
  missing_items: string[]
  clarification_questions: QualityClarificationQuestion[]
  unanswered_count: number
}

export interface VisitReportSchema {
  schema_version: string
  visit_information: {
    employee_name: string
    customer_name: string
    customer_type_hint: string
    visit_date: string
    visit_time: string
    location: string
    visit_category: string
    visit_purpose?: string
  }
  visit_summary: {
    summary: string
    main_discussion_points: string[]
    customer_feedback: string
    business_observations?: string[]
  }
  customer_requirements: {
    products_or_services_requested: string[]
    issues_or_complaints: string[]
    special_requirements: string[]
  }
  orders?: OrderItemSchema[]
  payment_details?: PaymentDetailSchema[]
  commitments_made: CommitmentItemSchema[]
  business_opportunities: {
    potential_orders: string[]
    sales_opportunities: string[]
    upselling_or_cross_selling: string[]
  }
  action_items: ActionItemSchema[]
  follow_up: {
    next_follow_up_date_iso: string | null
    next_follow_up_date_raw: string
    purpose: string
    suggested_channel: ChannelType
  }
  important_warnings: {
    pending_payments: string[]
    missed_commitments: string[]
    unresolved_complaints: string[]
    urgent_matters: string[]
  }
  detected_languages: string[]
  uncertain_or_unclear_items: UncertainItem[]
  missing_fields: string[]
  source_fact_grounding: string[]
  evidence_quotes?: EvidenceQuoteSchema[]
  industry_details?: IndustryDetailsSchema | null
}

export interface AudioRecording {
  id: string
  visit_id: string
  original_filename: string
  mime_type: string
  file_size_bytes: number
  duration_seconds: number | null
  sha256_hash: string
  language_hint: string | null
  processing_status: string
  processing_error: string | null
  retention_expires_at: string | null
  created_at: string
}

export interface Transcription {
  id: string
  visit_id: string
  recording_id: string | null
  provider: string
  model_name: string
  detected_language: string | null
  raw_text: string
  edited_text: string | null
  effective_text: string
  segments_json: Array<Record<string, unknown>>
  uncertain_segments_json: Array<{ text?: string; reason?: string; start?: number; end?: number }>
  confidence_score: number | null
  is_user_edited: boolean
  edited_at: string | null
  created_at: string
}

export interface AIReport {
  id: string
  visit_id: string
  transcription_id: string | null
  schema_version: string
  source_mode: 'openai_structured' | 'manual_entry' | 'seeded_demo' | string
  model_name: string
  structured_json: VisitReportSchema
  confirmed_json: VisitReportSchema | null
  extraction_warnings_json: string[]
  clarification_questions_json: Array<UncertainItem | QualityClarificationQuestion>
  quality_check_json?: ReportQualityCheck | null
  clarification_answers_json?: Record<string, string>
  is_user_edited: boolean
  is_confirmed: boolean
  confirmed_at: string | null
  created_at: string
  updated_at: string
}

export interface ActionItemRecord {
  id: string
  visit_id: string
  customer_id: string | null
  customer_name: string | null
  executive_name: string | null
  assigned_to_user_id: string | null
  title: string
  description: string
  responsible_person: string
  responsible_role: string
  due_date: string | null
  due_date_raw: string | null
  priority: PriorityLevel
  status: 'pending' | 'in_progress' | 'completed' | 'overdue' | 'cancelled'
  confidence: ConfidenceLevel
  completed_at: string | null
  created_at: string
}

export interface CommitmentRecord {
  id: string
  visit_id: string
  customer_id: string | null
  customer_name: string | null
  executive_name: string | null
  owner_type: 'employee' | 'customer'
  commitment_type: string
  description: string
  amount_or_quantity: string | null
  due_date: string | null
  due_date_raw: string | null
  status: 'pending' | 'completed' | 'overdue' | 'cancelled'
  confidence: ConfidenceLevel
  resolved_at: string | null
  created_at: string
}

export interface FollowUpMessage {
  id: string
  visit_id: string
  customer_id: string | null
  channel: ChannelType
  language: LanguagePref
  tone: 'professional' | 'friendly'
  subject: string | null
  body: string
  model_name: string
  is_user_edited: boolean
  status: 'draft' | 'copied' | 'authorized' | 'sent_manually'
  copied_at: string | null
  authorized_for_use_at: string | null
  created_at: string
  updated_at: string
}

export interface VisitListItem {
  id: string
  visit_date: string
  visit_time: string | null
  visit_category: string
  status: string
  source_type: string
  location_text: string | null
  executive_id: string
  executive_name: string
  customer_id: string | null
  customer_name: string | null
  has_audio: boolean
  has_report: boolean
  report_source_mode: string | null
  open_actions_count: number
  overdue_count: number
  possible_duplicate_of_id: string | null
  summary_snippet: string | null
  created_at: string
  updated_at: string
}

export interface VisitDetail {
  id: string
  organization_id: string
  team_id: string | null
  executive_id: string
  executive_name: string
  customer_id: string | null
  customer_name: string | null
  customer_phone: string | null
  customer_email: string | null
  location_id: string | null
  location_text: string | null
  visit_date: string
  visit_time: string | null
  visit_category: string
  status: string
  source_type: string
  possible_duplicate_of_id: string | null
  confirmed_at: string | null
  created_at: string
  updated_at: string
  recordings: AudioRecording[]
  transcriptions: Transcription[]
  latest_report: AIReport | null
  action_items: ActionItemRecord[]
  commitments: CommitmentRecord[]
  follow_up_messages: FollowUpMessage[]
}

export interface ExecutiveDashboardData {
  total_visits_today: number
  reports_generated: number
  pending_follow_ups: number
  completed_follow_ups: number
  outstanding_commitments: number
  overdue_items: number
  needs_review_count: number
  recent_visits: VisitListItem[]
  urgent_action_items: ActionItemRecord[]
}

export interface ManagerDashboardData {
  total_team_visits: number
  confirmed_reports: number
  pending_review: number
  pending_commitments: number
  overdue_follow_ups: number
  completed_action_items: number
  sales_opportunities_count: number
  customer_complaints_count: number
  employee_activity: Array<{
    employee_id: string
    employee_name: string
    email: string
    team_name: string | null
    total_visits: number
    confirmed_reports: number
    pending_commitments: number
    overdue_items: number
  }>
  daily_trend: Array<{
    date: string
    total_visits: number
    confirmed_visits: number
  }>
  category_breakdown: Array<{
    category: string
    count: number
  }>
  opportunities: Array<{
    visit_id: string
    customer_name: string
    executive_name: string
    visit_date: string
    text: string
    kind: string
  }>
  complaints: Array<{
    visit_id: string
    customer_name: string
    executive_name: string
    visit_date: string
    text: string
    kind: string
  }>
}

export interface NotificationItem {
  id: string
  visit_id: string | null
  type: string
  title: string
  message: string
  severity: 'info' | 'warning' | 'urgent'
  is_read: boolean
  read_at: string | null
  created_at: string
}

export interface AuditLogItem {
  id: string
  actor_user_id: string | null
  actor_name: string | null
  entity_type: string
  entity_id: string
  action: string
  summary: string
  before_json: Record<string, unknown> | null
  after_json: Record<string, unknown> | null
  ip_address: string | null
  created_at: string
}
