export type RiskSeverity = 'CRITICAL' | 'HIGH' | 'MODERATE' | 'LOW';

export type RiskCategory = 
  | 'LIQUIDATED_DAMAGES'
  | 'PAY_WHEN_PAID'
  | 'UNCAPPED_LIABILITY'
  | 'INDEMNITY_IMBALANCE'
  | 'TERMINATION_HAZARDS'
  | 'SOLAR_INTERCONNECTION'
  | 'WARRANTY_LATENT_DEFECTS';

export interface RedFlagClause {
  clause_id: string;
  clause_title: string;
  risk_category: RiskCategory;
  severity: RiskSeverity;
  verbatim_excerpt: string;
  commercial_risk_analysis: string;
  estimated_financial_exposure: string;
  recommended_redline: string;
}

export interface MissingScopeGap {
  gap_id: string;
  trade_discipline: string;
  missing_scope_title: string;
  severity: RiskSeverity;
  exposure_rationale: string;
  contractual_qualification_fix: string;
}

export interface NegotiationPriorityItem {
  priority: number;
  issue: string;
  negotiation_leverage: 'CRITICAL' | 'VERY_HIGH' | 'HIGH' | 'MEDIUM' | 'STANDARD';
  action: string;
}

export interface ContractAuditResult {
  project_reference: string;
  audit_timestamp: string;
  total_pages_scanned: number;
  faiss_chunks_indexed: number;
  overall_contract_risk_score: number;
  commercial_exposure_grade: string;
  liquidated_damages_daily_exposure: string;
  pay_when_paid_traps_detected: number;
  uncapped_liability_detected: boolean;
  executive_commercial_summary: string;
  red_flag_clauses: RedFlagClause[];
  missing_scope_gaps: MissingScopeGap[];
  negotiation_priority_matrix: NegotiationPriorityItem[];
}

export interface TenderLineItem {
  item_code?: string;
  trade_discipline: string;
  scope_description: string;
  unit_of_measure: string;
  estimated_quantity: number;
  tender_unit_rate: number;
}

export type MarginRiskClassification = 
  | 'CRITICAL_DEFICIT'
  | 'MARGIN_COMPRESSION'
  | 'COMMERCIALLY_VIABLE'
  | 'PROFIT_SURPLUS';

export interface EvaluatedLineItem extends TenderLineItem {
  baseline_cost_rate: number;
  minimum_acceptable_rate: number;
  variance_percentage: number;
  total_tender_cost: number;
  total_baseline_cost: number;
  margin_exposure_shortfall: number;
  risk_classification: MarginRiskClassification;
  procurement_recommendation: string;
}

export interface MarginCheckResult {
  project_name: string;
  total_tender_contract_value: number;
  total_baseline_cost_requirement: number;
  net_margin_variance_amount: number;
  net_margin_variance_percentage: number;
  overall_tender_margin_health: 'AT_RISK' | 'COMPRESSED' | 'HEALTHY';
  items_analyzed_count: number;
  underpriced_items_count: number;
  evaluated_items: EvaluatedLineItem[];
  commercial_recommendations: string[];
}

export interface SendBriefPayload {
  recipient_email: string;
  project_name: string;
  subcontractor_entity: string;
  contract_risk_score: number;
  commercial_grade: string;
  total_margin_exposure: number;
  critical_red_flags_count: number;
  high_priority_gaps_count: number;
  executive_summary: string;
  red_flags: Array<{
    clause_id: string;
    clause_title: string;
    commercial_risk_analysis: string;
    recommended_redline: string;
  }>;
  margin_warnings: Array<{
    scope_description: string;
    margin_exposure_shortfall: number;
    procurement_recommendation: string;
  }>;
  negotiation_action_items: string[];
}

export interface SendBriefResponse {
  status: string;
  message: string;
  delivery_id?: string;
  recipient: string;
  simulated: boolean;
  html_preview?: string;
}
