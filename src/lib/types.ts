export type RiskSeverity = 'CRITICAL' | 'HIGH' | 'MODERATE' | 'LOW';

export type UserRole = 
  | 'commercial_director'
  | 'quantity_surveyor'
  | 'site_project_manager';

export interface TeamMember {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  project_scope: string;
  date_added: string;
  status: 'ACTIVE' | 'PENDING' | 'REVOKED';
}

export interface GovernanceAuditEntry {
  id: string;
  timestamp: string;
  actor_name: string;
  actor_role: UserRole;
  action_type: 
    | 'ACCESS_GRANTED'
    | 'ACCESS_REVOKED'
    | 'ROLE_CHANGED'
    | 'PLAYBOOK_EDIT'
    | 'DIRECTOR_SIGN_OFF'
    | 'TRANSMITTAL_DISPATCHED'
    | 'VARIATION_ESCALATED';
  description: string;
  project_reference?: string;
  severity_level?: 'INFO' | 'CRITICAL' | 'APPROVAL';
}

export type WorkflowModule = 
  | 'subcontract_tender'
  | 'change_order'
  | 'coi_compliance'
  | 'pay_application';

export type CurrencyCode = 'USD' | 'AED' | 'GBP' | 'SAR' | 'PKR' | 'EUR' | 'AUD';

export type ContractStandard = 'FIDIC' | 'JCT' | 'NEC' | 'AIA' | 'Bespoke';

export interface AuditFinding {
  finding_id: string;
  category: string;
  severity: RiskSeverity;
  issue_title: string;
  verbatim_excerpt?: string | null;
  page_number?: number | null;
  clause_reference?: string | null;
  char_offset?: number | null;
  evidence_status?: 'VERIFIED_EXCERPT' | 'POTENTIAL_OMISSION' | 'UNVERIFIED_RISK';
  is_omission?: boolean;
  commercial_impact: string;
  commercial_risk_analysis?: string;
  policy_or_threshold_breached: string;
  recommended_action: string;
  suggested_redline?: string;
  original_suggested_redline?: string;
  accepted?: boolean;
  financial_exposure?: number;
  exposure_rating?: 'LOW' | 'MEDIUM' | 'HIGH';
  requires_director_sign_off?: boolean;
  director_signed_off?: boolean;
  signed_off_by?: string;
  signed_off_at?: string;
  escalated_by?: string;
  escalated_at?: string;
}

export interface PushbackEmail {
  subject: string;
  recipient: string;
  body_text: string;
  executive_summary: string;
  closing_statement: string;
}

export interface ConstructionAuditResponse {
  audit_id: string;
  doc_type: WorkflowModule;
  currency: string;
  contract_standard: string;
  project_reference: string;
  audit_timestamp: string;
  overall_risk_score: number;
  risk_grade: string;
  compliance_status: 'COMPLIANT' | 'CONDITIONAL_APPROVAL_REQUIRED' | 'REJECTED_NON_COMPLIANT';
  site_clearance_verdict?: 'Cleared for Site' | 'Hold Mobilization';
  executive_summary: string;
  workflow_metrics: Record<string, any>;
  findings: AuditFinding[];
  pushback_draft?: PushbackEmail;
  mandatory_action_items: string[];
}

export interface SOVLineItem {
  item_number: string;
  description: string;
  scheduled_value: number;
  previous_billed: number;
  current_billed: number;
  materials_stored: number;
  completed_pct?: number;
  claimed_completed_pct?: number;
  total_billed_to_date?: number;
  balance_to_finish?: number;
  billed_pct?: number;
  overbilled_amount?: number;
  formatted_overbilled_amount?: string;
  variance_status?: 'COMPLIANT' | 'CRITICAL_OVERBILLING' | 'FRONT_LOADED_BILLING' | 'UNIT_RATE_DISCREPANCY';
  variance_notes?: string;
}

export interface PayAppAuditResult {
  audit_id: string;
  project_name: string;
  currency: string;
  contract_standard: string;
  application_number: number;
  period_ending: string;
  contract_sum: number;
  formatted_contract_sum: string;
  total_scheduled_value: number;
  formatted_total_scheduled_value: string;
  total_previous_billed: number;
  total_current_billed: number;
  formatted_total_current_billed: string;
  total_materials_stored: number;
  total_billed_to_date: number;
  formatted_total_billed_to_date: string;
  percent_complete: number;
  retention_rate_pct: number;
  current_retention_withheld: number;
  formatted_current_retention_withheld: string;
  total_retention_withheld: number;
  net_payment_recommended: number;
  formatted_net_payment_recommended: string;
  overbilling_detected: boolean;
  overbilled_amount: number;
  formatted_overbilled_amount: string;
  missing_lien_waiver: boolean;
  compliance_status: 'APPROVED_FOR_PAYMENT' | 'APPROVED_AS_NOTED_WITHHOLDINGS' | 'REJECTED_REBILLING_REQUIRED';
  duckdb_query_metrics: Record<string, any>;
  line_item_variances: SOVLineItem[];
  audit_flags: string[];
  commercial_recommendations: string[];
}

export interface PlaybookSettings {
  currency: string;
  max_liquidated_damages_cap_pct: number;
  allow_pay_if_paid: boolean;
  standard_overhead_markup_pct: number;
  standard_profit_markup_pct: number;
  min_general_liability_per_occurrence: number;
  min_umbrella_liability: number;
  standard_retention_pct: number;
  notice_window_days: number;
}

export interface ProjectOption {
  id: string;
  name: string;
  sector: 'High-Rise Commercial' | 'Luxury Interior Fit-Out' | 'Energy & Civil EPC' | 'Corporate Commercial';
  contract_standard: ContractStandard;
  default_currency: CurrencyCode;
}
