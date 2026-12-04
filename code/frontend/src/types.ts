export type RoleType = 'admin' | 'marketer' | 'operator' | 'director';

export type NavTab =
  | 'ingestion'
  | 'patients'
  | 'offers'
  | 'call_center'
  | 'analytics'
  | 'users';

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: RoleType;
  is_active: boolean;
  created_at: string;
}

export interface PatientSummary {
  patient_id: string;
  full_name: string;
  phone?: string | null;
  gender?: string | null;
  rfm_segment: string;
  ltv_total: number;
  total_visits: number;
  last_visit_date?: string | null;
  do_not_disturb_until?: string | null;
  is_dnd_active: boolean;
  needs_hygiene: boolean;
  unfinished_treatment: boolean;
  financial_balance: number;
  latest_context?: string | null;
  recommended_action?: 'call' | 'message' | null;
  priority?: 'high' | 'medium' | 'normal' | null;
  ai_rationale?: string | null;
}

export interface VisitItem {
  service_name: string;
  doctor_name: string;
  qty: number;
  price: number;
  line_sum: number;
}

export interface Visit {
  visit_id: number;
  visit_date: string;
  author?: string | null;
  raw_comment?: string | null;
  total_sum: number;
  source_layer: string;
  items: VisitItem[];
}

export interface PatientFlag {
  flag_id: string;
  source_visit_id: number;
  do_not_disturb_until?: string | null;
  needs_hygiene: boolean;
  unfinished_treatment: boolean;
  financial_balance: number;
  inferred_context?: string | null;
  extracted_at: string;
}

export interface AiOffer {
  offer_id: string;
  patient_id: string;
  patient_name?: string | null;
  patient_phone?: string | null;
  rfm_segment?: string | null;
  ltv_total?: number | null;
  source_visit_id?: number | null;
  llm_provider: string;
  anonymized_prompt: string;
  offer_text: string;
  call_script: string;
  channel: string;
  recommended_action: 'call' | 'message';
  priority: 'high' | 'medium' | 'normal';
  ai_rationale?: string | null;
  status: 'Draft' | 'Approved' | 'Rejected';
  trigger_reason?: string | null;
  estimated_revenue: number;
  created_at: string;
  approved_at?: string | null;
}

export interface OffersSummary {
  total: number;
  draft: number;
  approved: number;
  rejected: number;
  call_recommended: number;
  message_recommended: number;
  high_priority: number;
  potential_revenue: number;
}

export interface CallTask {
  task_id: string;
  patient_id: string;
  patient_name?: string | null;
  patient_phone?: string | null;
  rfm_segment?: string | null;
  ltv_total?: number | null;
  offer_id?: string | null;
  reason: string;
  financial_balance: number;
  recommended_action: 'call' | 'message';
  priority: 'high' | 'medium' | 'normal';
  ai_rationale?: string | null;
  message_text?: string | null;
  call_script: string;
  status: 'Новый' | 'В работе' | 'Не дозвон' | 'Записан в МИС';
  notes?: string | null;
  expected_revenue: number;
  created_at: string;
  updated_at: string;
}

export interface CallCenterSummary {
  total: number;
  to_call: number;
  to_message: number;
  high_priority: number;
  in_work: number;
  booked: number;
  booked_revenue: number;
}

export interface PatientDetail {
  profile: PatientSummary;
  admin_notes?: string | null;
  flags: PatientFlag[];
  visits: Visit[];
  offers: AiOffer[];
  call_tasks: CallTask[];
}

export interface IngestResult {
  status: string;
  duplicate: boolean;
  filename: string;
  sha256: string;
  rows_processed: number;
  steps: string[];
  created_offers: number;
  dnd_blocked: number;
  affected_patients: string[];
  files_total?: number;
  files_processed?: number;
  files_duplicate?: number;
  files_failed?: number;
}

export interface IngestJob {
  job_id: string;
  filename: string;
  status: 'queued' | 'parsing' | 'ai_processing' | 'completed' | 'failed';
  files_total: number;
  files_unpacked: number;
  files_parsed: number;
  files_duplicate: number;
  files_failed: number;
  visits_saved: number;
  ai_total: number;
  ai_completed: number;
  created_offers: number;
  dnd_blocked: number;
  steps: string[];
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface LlmStatus {
  active_provider: 'ollama' | 'api_fallback' | 'offline_rules';
  label: string;
  model: string;
  ollama_reachable: boolean;
  ollama_error?: string | null;
  fallback_configured: boolean;
  fallback_provider: string;
  fallback_model: string;
}

export interface IngestLog {
  ingest_id: string;
  filename: string;
  sha256: string;
  rows_processed: number;
  status: string;
  pipeline_steps: string[];
  uploaded_by_email?: string | null;
  created_at: string;
}

export interface AnalyticsOverview {
  total_revenue: number;
  avg_ltv: number;
  avg_check: number;
  churn_risk_count: number;
  one_time_churned_count: number;
  unfinished_count: number;
  implant_patients_count: number;
  hygiene_only_count: number;
  empty_visits: number;
  empty_visits_rate: number;
  potential_recovery_revenue: number;
  call_conversion_rate: number;
  recovered_revenue: number;
  total_patients: number;
  total_visits: number;
  monthly_revenue: { month: string; revenue: number; visits: number }[];
  rfm_distribution: { segment: string; count: number }[];
  top_services: { service_name: string; category: string; revenue: number; count: number }[];
  top_categories: { category: string; revenue: number; count: number }[];
  top_doctors: { doctor_name: string; revenue: number; visits_count: number }[];
  return_funnel: { stage: string; count: number }[];
}

export const ROLE_LABELS: Record<RoleType, string> = {
  admin: 'Администратор',
  operator: 'Оператор колл-центра',
  marketer: 'Маркетолог',
  director: 'Руководитель',
};
