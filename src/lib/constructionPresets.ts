import {
  ConstructionAuditResponse,
  PayAppAuditResult,
  ProjectOption,
  WorkflowModule,
  CurrencyCode,
  TeamMember,
  GovernanceAuditEntry,
} from "./types";

export const PORTFOLIO_PROJECT_OPTION: ProjectOption = {
  id: "proj-portfolio",
  name: "All Active Sites — Executive Portfolio (3 Projects)",
  sector: "High-Rise Commercial",
  contract_standard: "AIA",
  default_currency: "USD",
};

export const INITIAL_TEAM_ROSTER: TeamMember[] = [
  {
    id: "seat-01",
    name: "Seat 01 — Commercial Director",
    email: "director@company.com",
    role: "commercial_director",
    project_scope: "All Portfolio Sites",
    date_added: "2026-01-10",
    status: "ACTIVE",
  },
  {
    id: "seat-02",
    name: "Seat 02 — Head of Commercial Operations",
    email: "operations@company.com",
    role: "commercial_director",
    project_scope: "All Portfolio Sites",
    date_added: "2026-01-15",
    status: "ACTIVE",
  },
  {
    id: "seat-03",
    name: "Seat 03 — Senior Quantity Surveyor",
    email: "qs@company.com",
    role: "quantity_surveyor",
    project_scope: "Skyline Commercial Tower & Fit-Out — Phase II",
    date_added: "2026-02-01",
    status: "ACTIVE",
  },
  {
    id: "seat-04",
    name: "Seat 04 — Site Project Manager",
    email: "site.pm@company.com",
    role: "site_project_manager",
    project_scope: "Mayfair Luxury Retail Boutique — Unit 04",
    date_added: "2026-02-14",
    status: "ACTIVE",
  },
];

export const INITIAL_GOVERNANCE_AUDIT_TRAIL: GovernanceAuditEntry[] = [
  {
    id: "gov-01",
    timestamp: "2026-11-27 12:45:10",
    actor_name: "Seat 01 — Commercial Director",
    actor_role: "commercial_director",
    action_type: "DIRECTOR_SIGN_OFF",
    description: "Authorized Critical Risk Qualification Rider on TENDER-01 (Contingent Pay-if-Paid Trap)",
    project_reference: "Skyline Commercial Tower & Fit-Out — Phase II",
    severity_level: "APPROVAL",
  },
  {
    id: "gov-02",
    timestamp: "2026-11-27 11:30:22",
    actor_name: "Seat 03 — Senior Quantity Surveyor",
    actor_role: "quantity_surveyor",
    action_type: "VARIATION_ESCALATED",
    description: "Escalated Change Order #14 ($92,400.00) to Commercial Director for threshold approval",
    project_reference: "Skyline Commercial Tower & Fit-Out — Phase II",
    severity_level: "CRITICAL",
  },
  {
    id: "gov-03",
    timestamp: "2026-11-27 10:15:04",
    actor_name: "Seat 02 — Head of Commercial Operations",
    actor_role: "commercial_director",
    action_type: "PLAYBOOK_EDIT",
    description: "Updated Playbook Liquidated Damages Ceiling to strict 10% contract cap",
    project_reference: "All Portfolio Sites",
    severity_level: "INFO",
  },
  {
    id: "gov-04",
    timestamp: "2026-11-26 16:40:00",
    actor_name: "Seat 01 — Commercial Director",
    actor_role: "commercial_director",
    action_type: "ACCESS_GRANTED",
    description: "Granted Site Project Manager seat for Mayfair Luxury Retail Unit 04",
    project_reference: "Mayfair Luxury Retail Boutique — Unit 04",
    severity_level: "INFO",
  },
  {
    id: "gov-05",
    timestamp: "2026-11-26 14:12:35",
    actor_name: "Seat 03 — Senior Quantity Surveyor",
    actor_role: "quantity_surveyor",
    action_type: "TRANSMITTAL_DISPATCHED",
    description: "Dispatched Schedule E qualifications transmittal for Skyline Commercial Subcontract",
    project_reference: "Skyline Commercial Tower & Fit-Out — Phase II",
    severity_level: "INFO",
  },
];

export const PROJECT_OPTIONS: ProjectOption[] = [
  {
    id: "proj-1",
    name: "Skyline Commercial Tower & Fit-Out — Phase II",
    sector: "High-Rise Commercial",
    contract_standard: "AIA",
    default_currency: "USD",
  },
  {
    id: "proj-2",
    name: "Mayfair Luxury Retail Boutique — Unit 04",
    sector: "Luxury Interior Fit-Out",
    contract_standard: "JCT",
    default_currency: "GBP",
  },
  {
    id: "proj-3",
    name: "Dubai Marina Commercial Towers & Hotel",
    sector: "High-Rise Commercial",
    contract_standard: "FIDIC",
    default_currency: "AED",
  },
  {
    id: "proj-4",
    name: "Riyadh Financial Plaza Category B Fit-Out",
    sector: "Corporate Commercial",
    contract_standard: "Bespoke",
    default_currency: "SAR",
  },
];

export const CURRENCY_LIST: { code: CurrencyCode; label: string; symbol: string }[] = [
  { code: "USD", label: "USD ($)", symbol: "$" },
  { code: "AED", label: "AED (AED)", symbol: "AED " },
  { code: "GBP", label: "GBP (£)", symbol: "£" },
  { code: "SAR", label: "SAR (SAR)", symbol: "SAR " },
  { code: "PKR", label: "PKR (Rs)", symbol: "Rs " },
  { code: "EUR", label: "EUR (€)", symbol: "€" },
  { code: "AUD", label: "AUD (A$)", symbol: "A$" },
];

export function getCurrencySymbol(currency: string = "USD"): string {
  const c = currency.toUpperCase().trim();
  const found = CURRENCY_LIST.find((item) => item.code === c);
  return found ? found.symbol : `${c} `;
}

export function formatCurrencyValue(amount: number, currency: string = "USD"): string {
  const sym = getCurrencySymbol(currency);
  return `${sym}${amount.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

/**
 * Formats risk figures inside preset/audit narrative strings into the active project currency
 * when the user switches currencies (e.g. USD -> GBP, SAR, PKR, AED, EUR).
 */
export function localizeCurrencyText(
  text: string | undefined | null,
  sourceCurrency: string | undefined,
  targetCurrency: string
): string {
  if (!text) return "";
  const src = (sourceCurrency || "USD").toUpperCase().trim();
  const tgt = (targetCurrency || "USD").toUpperCase().trim();
  if (src === tgt) return text;

  const targetSym = getCurrencySymbol(tgt);
  if (src === "USD") return text.replace(/\$(?=\d)/g, targetSym);
  if (src === "GBP") return text.replace(/£(?=\d)/g, targetSym);
  if (src === "EUR") return text.replace(/€(?=\d)/g, targetSym);
  if (src === "AUD") return text.replace(/A\$(?=\d)/g, targetSym);
  if (src === "AED") return text.replace(/AED\s+(?=\d)/g, targetSym);
  if (src === "SAR") return text.replace(/SAR\s+(?=\d)/g, targetSym);
  if (src === "PKR") return text.replace(/(?:PKR|Rs)\s+(?=\d)/g, targetSym);
  return text;
}

// ==============================================================================
// 1. PRE-BID & SUBCONTRACTS PRESETS
// ==============================================================================
export const SUBCONTRACT_PRESETS = [
  {
    id: "subcontract-gc",
    title: "GC Commercial Subcontract Tender",
    subtitle: "High-Rise Structural & MEP Package",
    currency: "USD",
    contract_standard: "AIA",
    documentText: `COMMERCIAL SUBCONTRACT AGREEMENT
Project: Skyline Commercial Tower & Fit-Out — Phase II
Contractor: Apex Commercial Constructors LLC
Subcontractor: Apex Tower Systems Corp

ARTICLE 4: PAYMENT AND CASH FLOW
4.2 Pay-If-Paid Condition Precedent: Receipt of payment by Contractor from Owner shall be an express condition precedent to Contractor's obligation to make any payment to Subcontractor. Subcontractor explicitly assumes the credit risk and financial solvency risk of Owner.

ARTICLE 9: SCHEDULE, DELAYS AND LIQUIDATED DAMAGES
9.1 Time of Essence: Guaranteed Substantial Completion is October 15, 2026.
9.2 Liquidated Damages: If Subcontractor fails to achieve Substantial Completion by the guaranteed date, Subcontractor shall pay Contractor liquidated damages of $8,500 per calendar day. Said damages shall accrue without financial limitation or cap, and shall not be deemed a penalty.

ARTICLE 11: CONTRA-CHARGES AND BACK-CHARGES
11.1 Re-work Deductions: Contractor reserves the unilateral right to back-charge Subcontractor for any cleanup, re-work, or corrective tasks at Contractor's sole discretion without notice, and deduct from any monies due.

ARTICLE 14: INDEMNIFICATION
14.1 Broad Form: Subcontractor shall defend, indemnify and hold harmless Contractor and Owner from all claims, damages, liabilities, and attorney's fees arising out of the Work, regardless of whether caused in part by the negligence or fault of Contractor or Owner.

ARTICLE 18: TERMINATION FOR CONVENIENCE
18.1 Cancellation: Contractor may terminate this Subcontract for convenience at any time at Contractor's sole discretion without further liability, restocking fees, or demobilization payment.

ARTICLE 22: SCOPE OF WORK AND HOUSEKEEPING
22.1 Scope Interfaces: Subcontractor shall provide daily broom cleanup, debris haul-off to offsite dumpsters, temporary power generators, and patching behind other trades. Contract sum is fixed-price with no material price escalation for copper or structural steel.`,
    initialAudit: {
      audit_id: "AUDIT-TENDER-GC01",
      doc_type: "subcontract_tender",
      currency: "USD",
      contract_standard: "AIA",
      project_reference: "Skyline Commercial Tower & Fit-Out — Phase II",
      audit_timestamp: "2026-11-27T12:00:00Z",
      overall_risk_score: 84,
      risk_grade: "CRITICAL_RISK (D)",
      compliance_status: "REJECTED_NON_COMPLIANT",
      executive_summary:
        "Tender review flagged 5 critical deal-breaker terms. The subcontract shifts owner insolvency risk via strict pay-if-paid wording, imposes uncapped liquidated damages of $8,500/day, allows unilateral back-charges without 48-hour cure notice, and forces uninsurable broad-form indemnity for general contractor fault. Immediate addendum required before commercial sign-off.",
      workflow_metrics: {
        pay_if_paid_detected: true,
        liquidated_damages_cap_pct: "UNCAPPED",
        has_48h_cure_notice: false,
        broad_form_indemnity_detected: true,
        asymmetric_termination_detected: true,
        material_escalation_clause_present: false,
      },
      findings: [
        {
          finding_id: "TENDER-01",
          category: "PAY_WHEN_PAID",
          severity: "CRITICAL",
          issue_title: "Contingent Pay-If-Paid Trap Shifting Owner Insolvency to Subcontractor",
          verbatim_excerpt:
            "Receipt of payment by Contractor from Owner shall be an express condition precedent to Contractor's obligation to make any payment to Subcontractor.",
          commercial_impact:
            "Shifts upstream developer default directly to our balance sheet. If the owner halts debt draws or enters receivership, we cannot enforce prompt-payment rights while our trade payroll remains fully due.",
          policy_or_threshold_breached: "Violates Company Playbook: allow_pay_if_paid is False. Contingent pay-if-paid clauses are forbidden.",
          recommended_action: "Strike condition precedent. Replace with standard 30-day payment timing covenant.",
          suggested_redline:
            "STRIKE: 'condition precedent to Contractor's obligation to make any payment'\nINSERT: 'Contractor shall pay Subcontractor within thirty (30) days of progress invoice approval, regardless of Owner remittance timing.'",
          financial_exposure: 185000,
          exposure_rating: "HIGH",
          accepted: false,
        },
        {
          finding_id: "TENDER-02",
          category: "LIQUIDATED_DAMAGES",
          severity: "CRITICAL",
          issue_title: "Uncapped Liquidated Damages of $8,500/Day for Substantial Completion Delays",
          verbatim_excerpt:
            "Subcontractor shall pay Contractor liquidated damages of $8,500 per calendar day. Said damages shall accrue without financial limitation or cap.",
          commercial_impact:
            "A 20-day jobsite delay wipes out $170,000, completely erasing our planned 8% trade margin on this $1.8M package. Zero aggregate ceiling means catastrophic exposure.",
          policy_or_threshold_breached: "Exceeds Company Playbook ceiling: Max Liquidated Damages cap must not exceed 10% of contract sum.",
          recommended_action: "Cap aggregate delay damages at 10% and insert day-for-day Extension of Time (EOT) relief.",
          suggested_redline:
            "INSERT: 'provided that aggregate liquidated damages for delay shall not exceed ten percent (10%) of the Subcontract Price, with day-for-day Extension of Time (EOT) for excusable, weather, or owner delays.'",
          financial_exposure: 170000,
          exposure_rating: "HIGH",
          accepted: false,
        },
        {
          finding_id: "TENDER-03",
          category: "CONTRA_CHARGES",
          severity: "HIGH",
          issue_title: "Unilateral Contra-Charges and Back-Charges Without 48-Hour Cure Notice",
          verbatim_excerpt:
            "Contractor reserves the unilateral right to back-charge Subcontractor for any cleanup, re-work, or corrective tasks at Contractor's sole discretion without notice.",
          commercial_impact:
            "Allows the general contractor to hire premium third-party labor and arbitrarily deduct contra-charges from our progress draws without giving our site foreman a chance to inspect or fix.",
          policy_or_threshold_breached: "Commercial Standard: Mandatory 48-hour written notice required prior to engaging third parties or deducting contra-charges.",
          recommended_action: "Insert mandatory 48-hour written cure notice before any re-work deduction can be assessed.",
          suggested_redline:
            "INSERT: 'Contractor shall provide Subcontractor at least forty-eight (48) hours written notice to inspect and rectify any alleged defect prior to engaging third parties or assessing any contra-charge.'",
          financial_exposure: 45000,
          exposure_rating: "MEDIUM",
          accepted: false,
        },
        {
          finding_id: "TENDER-04",
          category: "UNCAPPED_INDEMNITY",
          severity: "CRITICAL",
          issue_title: "Broad-Form Indemnification Covering Contractor's Own Contributory Fault",
          verbatim_excerpt:
            "Subcontractor shall defend, indemnify and hold harmless Contractor regardless of whether caused in part by the negligence or fault of Contractor or Owner.",
          commercial_impact:
            "Uninsurable risk transfer forcing our commercial liability policy to defend the general contractor for jobsite accidents caused by their own supervisors or other trades.",
          policy_or_threshold_breached: "Commercial Standard: Subcontractor indemnity must be strictly proportionate to its own comparative fault.",
          recommended_action: "Redline to proportionate fault (comparative negligence) and insert mutual waiver of consequential damages.",
          suggested_redline:
            "STRIKE: 'regardless of whether caused in part by the negligence or fault of Contractor'\nINSERT: 'to the extent caused by the proportionate negligence or willful misconduct of Subcontractor, its employees, or agents.'",
          financial_exposure: 120000,
          exposure_rating: "HIGH",
          accepted: false,
        },
        {
          finding_id: "TENDER-05",
          category: "SCOPE_BOUNDARY_AMBIGUITY",
          severity: "MODERATE",
          issue_title: "Vague Scope Boundary on Offsite Debris Haul-off and Temporary Site Power",
          verbatim_excerpt:
            "Subcontractor is responsible for cleanup, temporary power, dumpster haul-off, and patching behind other trades.",
          commercial_impact:
            "Fine print slips builder general conditions into our scope. Offsite dumpster cartage and central temp generators could add $25k–$40k in unbudgeted site overhead.",
          policy_or_threshold_breached: "Trade boundary rule: Trade contractors clean immediate work area to central builder dumpsters; builder provides temp power.",
          recommended_action: "Carve out offsite dumpsters and central temporary generators in bid qualifications.",
          suggested_redline:
            "INSERT: 'Subcontractor scope includes daily broom-cleaning of immediate work area to central dumpsters provided by Main Contractor. Offsite disposal, haul-off fees, and central site temp power provided by Contractor.'",
          financial_exposure: 35000,
          exposure_rating: "MEDIUM",
          accepted: false,
        },
      ],
      mandatory_action_items: [
        "Submit contract redline striking pay-if-paid condition precedent prior to signature.",
        "Cap liquidated damages at maximum 10% of subcontract sum ($180,000 ceiling).",
        "Insert mandatory 48-hour cure notice before any contra-charge or back-charge can be deducted.",
        "Carve out offsite debris cartage and confirm builder provides central temporary power.",
      ],
    } as ConstructionAuditResponse,
  },
  {
    id: "subcontract-fitout",
    title: "Luxury Retail Interior Fit-Out Agreement",
    subtitle: "Mayfair Retail Boutique Fit-Out",
    currency: "GBP",
    contract_standard: "JCT",
    documentText: `INTERIOR FIT-OUT SUB-CONTRACT (JCT DESIGN & BUILD BASIS)
Project: Mayfair Luxury Retail Boutique — Unit 04
Main Contractor: Kensington Prime Build Ltd
Trade Contractor: Mayfair Architectural Joinery Ltd

CLAUSE 6: PAYMENT & VALUATION
6.3 Extended Interim Remittance: Contractor shall value interim applications monthly. Monies shall be disbursed within 90 days from interim certification, strictly subject to receipt of developer development draw funds.

CLAUSE 12: NIGHT SHIFT RESTRICTIONS & NOISE LIQUIDATED DAMAGES
12.1 Fit-out operations within Mayfair luxury arcade must occur strictly between 22:00 and 06:00. Any mall security noise complaint shall trigger a direct £2,500 contra-charge without right of dispute.
12.2 Liquidated Damages for Late Opening: Subcontractor agrees to pay delay damages of £3,500 per calendar day uncapped.

CLAUSE 19: BESPOKE JOINERY TERMINATION
19.1 Mall Owner or Contractor may cancel or downscale architectural joinery millwork at any time for convenience with zero restocking compensation for imported Italian marble or custom fluted timber.`,
    initialAudit: {
      audit_id: "AUDIT-TENDER-FITOUT01",
      doc_type: "subcontract_tender",
      currency: "GBP",
      contract_standard: "JCT",
      project_reference: "Mayfair Luxury Retail Boutique — Unit 04",
      audit_timestamp: "2026-11-27T12:00:00Z",
      overall_risk_score: 79,
      risk_grade: "CRITICAL_RISK (D)",
      compliance_status: "REJECTED_NON_COMPLIANT",
      executive_summary:
        "Luxury fit-out subcontract audit flagged 4 critical traps. Contract imposes a 90-day payment delay contingent on developer draws, uncapped delay damages of £3,500/day for retail store opening, unilateral noise complaint contra-charges of £2,500, and allows termination of custom millwork without restocking reimbursement.",
      workflow_metrics: {
        pay_if_paid_detected: true,
        liquidated_damages_cap_pct: "UNCAPPED",
        has_48h_cure_notice: false,
        broad_form_indemnity_detected: false,
        asymmetric_termination_detected: true,
      },
      findings: [
        {
          finding_id: "FITOUT-01",
          category: "PAY_WHEN_PAID",
          severity: "CRITICAL",
          issue_title: "90-Day Extended Payment Backstop Sponsoring Developer Financing",
          verbatim_excerpt:
            "Monies shall be disbursed within 90 days from interim certification, strictly subject to receipt of developer development draw funds.",
          commercial_impact:
            "A 90-day pay cycle contingent on developer draws strains specialist joinery working capital. Millwork supply houses require 30-day payment.",
          policy_or_threshold_breached: "Violates UK Housing Grants Act 1996: Payment timing must have reasonable date and defined Pay Less Notice period.",
          recommended_action: "Reduce payment window to 30 days following Interim Valuation Date in compliance with JCT standard terms.",
          suggested_redline:
            "STRIKE: 'within 90 days from interim certification, strictly subject to receipt of developer draw funds'\nINSERT: 'within thirty (30) days from Interim Valuation Date in accordance with JCT Design and Build Sub-Contract terms.'",
          financial_exposure: 95000,
          exposure_rating: "HIGH",
          accepted: false,
        },
        {
          finding_id: "FITOUT-02",
          category: "LIQUIDATED_DAMAGES",
          severity: "HIGH",
          issue_title: "Uncapped Store Opening Delay Damages (£3,500/Day)",
          verbatim_excerpt:
            "Subcontractor agrees to pay delay damages of £3,500 per calendar day uncapped.",
          commercial_impact:
            "Late trade access by floor screeders could trigger 10 days of retail delay penalties (£35,000), consuming over 50% of the joinery gross margin.",
          policy_or_threshold_breached: "Playbook Ceiling: Liquidated damages must be capped at maximum 10% of subcontract sum.",
          recommended_action: "Cap delay damages at 10% and link delays to overall Practical Completion with day-for-day EOT relief.",
          suggested_redline:
            "INSERT: 'provided that aggregate delay damages shall not exceed five percent (5%) of the Sub-Contract Sum, with day-for-day EOT for excusable delays.'",
          financial_exposure: 35000,
          exposure_rating: "MEDIUM",
          accepted: false,
        },
        {
          finding_id: "FITOUT-03",
          category: "TERMINATION_FOR_CONVENIENCE",
          severity: "CRITICAL",
          issue_title: "Bespoke Millwork Cancellation Without Restocking Compensation",
          verbatim_excerpt:
            "Mall Owner or Contractor may cancel architectural joinery millwork at any time for convenience with zero restocking compensation for imported Italian marble or custom fluted timber.",
          commercial_impact:
            "Custom-milled boutique joinery cannot be returned to suppliers. If the luxury brand alters store design mid-flight, joinery contractor absorbs £42,000 in unrecoverable procurement.",
          policy_or_threshold_breached: "Commercial Standard: Cancellation of custom procurement requires full reimbursement for committed materials.",
          recommended_action: "Mandate 100% payment for cut, ordered, or off-site fabricated bespoke architectural materials.",
          suggested_redline:
            "INSERT: 'In the event of cancellation or downscaling, Contractor shall pay for all custom-ordered stone, timber, and off-site joinery fabrication completed to date.'",
          financial_exposure: 42000,
          exposure_rating: "HIGH",
          accepted: false,
        },
      ],
      mandatory_action_items: [
        "Align payment timing to JCT standard 30-day valuation cycle.",
        "Cap store opening delay damages at 5% of subcontract sum.",
        "Insert custom millwork procurement reimbursement clause for imported stone and timber.",
      ],
    } as ConstructionAuditResponse,
  },
];

// ==============================================================================
// 2. CHANGE ORDERS / VARIATIONS PRESETS
// ==============================================================================
export const CHANGE_ORDER_PRESETS = [
  {
    id: "co-mep-hvac",
    title: "MEP & HVAC Change Order #14",
    subtitle: "Chiller Plant Relocation & RFI #28",
    currency: "USD",
    contract_standard: "AIA",
    baselineSowTitle: "Signed Baseline SOW — Exhibit A (Electrical & Mechanical)",
    baselineSowText: `SECTION 23 00 00 - BASELINE HVAC & CHILLER SCOPE OF WORK
1.1 Inclusions:
- Furnish and install two 500-ton water-cooled centrifugal chillers in Level 04 mechanical room.
- Preparation of standard submittals, shop drawings, BIM coordination models, and pipe routing schematics.
- Daily cleanup and continuous debris removal to designated jobsite central dumpsters.
- Pressure testing, hydrostatic flushing, and balancing of chilled water hydronic loops.`,
    documentText: `CHANGE ORDER PROPOSAL #14 (COP-014)
Project: Skyline Commercial Tower & Fit-Out — Phase II
Main Contractor: Apex Commercial Constructors LLC
Trade Contractor: Metro Chiller & Piping Solutions LLC

DESCRIPTION OF ADDITIONAL WORK:
Item 1: Reroute 12-inch chilled water supply headers around unforeseen structural beam clash directed in RFI #28 ($64,500 direct cost).
Item 2: Architect in RFI #28 directs rerouting to occur 'at no additional cost to Owner and within existing scope'.
Item 3: Overtime labor for daily cleanup and debris removal following weekend header tie-ins ($8,200).
Item 4: Preparation of revised BIM shop drawings and submittals for altered piping line ($7,100).

PRICING BREAKDOWN:
- Direct Labor & Materials: $79,800.00
- Overhead & Profit Markup at 22%: $17,556.00
- Total Requested Change Order: $97,356.00

SCHEDULE & RELEASE OF CLAIMS:
Contractor requests 16 calendar days Extension of Time (EOT).
Acceptance of this Change Order constitutes full and final satisfaction of all time and cost claims; Contractor waives all rights to future Extension of Time (EOT) or delay costs for this event.`,
    initialAudit: {
      audit_id: "AUDIT-CO-MEP14",
      doc_type: "change_order",
      currency: "USD",
      contract_standard: "AIA",
      project_reference: "Skyline Commercial Tower & Fit-Out — Phase II",
      audit_timestamp: "2026-11-27T12:00:00Z",
      overall_risk_score: 72,
      risk_grade: "CRITICAL_RISK (D)",
      compliance_status: "REJECTED_NON_COMPLIANT",
      executive_summary:
        "Change Order #14 audit flagged 4 major commercial variances. The proposal bills a 22% OH&P markup (violating our 10% OH + 5% profit ceiling), attempts to absorb unpriced extra scope directed in RFI #28, claims duplicate baseline SOW items (cleanup and BIM submittals), and contains a dangerous waiver of Extension of Time (EOT) rights.",
      workflow_metrics: {
        claimed_oh_and_p_markup_pct: 22.0,
        max_allowable_oh_and_p: 15.0,
        baseline_scope_overlaps_detected: 2,
        unpriced_rfi_scope_detected: true,
        eot_waiver_clause_detected: true,
        requested_schedule_days: 16,
        has_cpm_time_impact_analysis: false,
      },
      findings: [
        {
          finding_id: "CO-01",
          category: "OH_AND_P_MARKUP",
          severity: "HIGH",
          issue_title: "Excessive OH&P Markup of 22% Breaches Contract 15% Cap",
          verbatim_excerpt:
            "Overhead & Profit Markup at 22%: $17,556.00 on direct labor and materials.",
          commercial_impact:
            "Billed markup of 22% inflates the change order by $5,586.00 above the contract allowable ceiling of 10% overhead and 5% profit (15% total). Main contractor / owner will deduct unapproved fee.",
          policy_or_threshold_breached: "Contract Rule: Maximum Change Order markup is strictly 10% Overhead + 5% Profit (15% total).",
          recommended_action: "Recalculate and trim markup to standard 10% OH and 5% profit ($11,970.00).",
          suggested_redline:
            "REVISE: 'Reduce combined contractor markup from 22% ($17,556) to 15% ($11,970) in accordance with contract Schedule of Rates.'",
          financial_exposure: 5586,
          exposure_rating: "LOW",
          accepted: false,
        },
        {
          finding_id: "CO-02",
          category: "UNAUTHORIZED_SCOPE_CLAIM",
          severity: "CRITICAL",
          issue_title: "Duplicate Scope: Daily Cleanup and BIM Shop Drawings in Base SOW",
          verbatim_excerpt:
            "Item 3: Cleanup following weekend header tie-ins ($8,200). Item 4: Revised BIM shop drawings ($7,100).",
          commercial_impact:
            "Baseline SOW Section 23 00 00 Clause 1.1 already mandates BIM submittals and continuous daily cleanup as part of base contract sum ($15,300 duplicate billing). Owner PM will reject the entire submission.",
          policy_or_threshold_breached: "Precedence Clause: Duplicate billing for tasks enumerated in baseline contract SOW is prohibited.",
          recommended_action: "Strike Item 3 (Cleanup) and Item 4 (BIM submittals) from variation quotation.",
          suggested_redline:
            "DISALLOW: Strike cleanup ($8,200) and standard BIM revisions ($7,100) from Change Order pricing as base contract commitments.",
          financial_exposure: 15300,
          exposure_rating: "MEDIUM",
          accepted: false,
        },
        {
          finding_id: "CO-03",
          category: "UNPRICED_RFI_EXTRA",
          severity: "CRITICAL",
          issue_title: "Unpriced Extra Scope Slipped Into RFI #28 Answer",
          verbatim_excerpt:
            "Architect in RFI #28 directs rerouting to occur 'at no additional cost to Owner and within existing scope'.",
          commercial_impact:
            "Architect directed physical structural pipe modifications while attempting to disclaim cost responsibility. Executing without a bilateral Change Order waives our right to $64,500 in direct piping costs.",
          policy_or_threshold_breached: "Change Management Protocol: Written Variation Notice required prior to executing altered work from RFI answers.",
          recommended_action: "Issue immediate formal Notice of Change Order confirming RFI #28 is extra work prior to welding.",
          suggested_redline:
            "NOTICE TO ARCHITECT: 'Direction in RFI #28 constitutes an out-of-scope physical change. Work is executed strictly subject to bilateral Change Order approval.'",
          financial_exposure: 64500,
          exposure_rating: "HIGH",
          accepted: false,
        },
        {
          finding_id: "CO-04",
          category: "EOT_RIGHTS_WAIVER",
          severity: "CRITICAL",
          issue_title: "Waiver of Extension of Time (EOT) Rights in Release Clause",
          verbatim_excerpt:
            "Acceptance of this Change Order constitutes full satisfaction; Contractor waives all rights to future Extension of Time (EOT) or delay costs.",
          commercial_impact:
            "Signing releases our right to claim 16 calendar days of critical path relief. If chiller delivery or electrical tie-ins slip, contractor faces $8,500/day in liquidated damages with zero defense.",
          policy_or_threshold_breached: "Commercial Practice: Acceptance of direct cost variations must expressly preserve critical path schedule impact.",
          recommended_action: "Strike waiver clause and insert express reservation of Extension of Time (EOT) rights.",
          suggested_redline:
            "STRIKE: 'waives all rights to future Extension of Time (EOT)'\nINSERT: 'Subcontractor expressly reserves all rights to claim an Extension of Time (EOT) and associated indirect costs if this change impacts the critical path.'",
          financial_exposure: 136000,
          exposure_rating: "HIGH",
          accepted: false,
        },
      ],
      mandatory_action_items: [
        "Trim OH&P markup from 22% to contract allowable 15% (saving $5,586).",
        "Deduct $15,300 in duplicate baseline cleanup and standard BIM drafting claims.",
        "Strike the EOT waiver language and confirm 16-day schedule impact evaluation.",
      ],
    } as ConstructionAuditResponse,
  },
  {
    id: "co-stone-facade",
    title: "Developer Design Variation #07",
    subtitle: "Architectural Travertine Cladding Swap",
    currency: "AED",
    contract_standard: "FIDIC",
    baselineSowTitle: "Signed Baseline SOW — Architectural Finishes & Cladding",
    baselineSowText: `FIDIC SILVER BOOK EXHIBIT C - ARCHITECTURAL EXTERIOR ENVELOPE
1. Scope Inclusions:
- Installation of 30mm natural Italian travertine stone cladding on podium exterior.
- 10-year manufacturer structural sealant and mechanical anchor stone warranty.
- Routine scaffolding and perimeter edge protection for installation crews.`,
    documentText: `VARIATION PROPOSAL #07 (VP-007) - STONE TO COMPOSITE PANEL
Project: Dubai Marina Commercial Towers & Hotel
Main Contractor: Arabian Main Contractors PJSC
Specialist Cladding: Gulf Facade Engineering LLC
Currency: AED

Item 1: Replace Level 01-04 Italian travertine stone cladding with aluminum composite paneling directed by Developer design revision (AED 420,000 direct cost).
Item 2: Delete 10-year stone warranty from subcontractor scope.
Item 3: Developer directs perimeter firestopping around brackets to be absorbed 'within existing contractor fee'.
Financial Summary:
- Direct Costs: AED 420,000.00
- Contractor Overhead & Profit at 25%: AED 105,000.00
- Total Variation Value: AED 525,000.00`,
    initialAudit: {
      audit_id: "AUDIT-CO-STONE07",
      doc_type: "change_order",
      currency: "AED",
      contract_standard: "FIDIC",
      project_reference: "Dubai Marina Commercial Towers & Hotel",
      audit_timestamp: "2026-11-27T12:00:00Z",
      overall_risk_score: 76,
      risk_grade: "CRITICAL_RISK (D)",
      compliance_status: "REJECTED_NON_COMPLIANT",
      executive_summary:
        "Variation Proposal #07 audit flagged excessive 25% OH&P markup (contract cap is 15%), unpriced perimeter firestopping pushed onto contractor, and unauthorized deletion of statutory warranty obligations under FIDIC Sub-Clause 13.",
      workflow_metrics: {
        claimed_oh_and_p_markup_pct: 25.0,
        max_allowable_oh_and_p: 15.0,
        unpriced_rfi_scope_detected: true,
      },
      findings: [
        {
          finding_id: "VAR-01",
          category: "OH_AND_P_MARKUP",
          severity: "HIGH",
          issue_title: "Excessive OH&P Markup of 25% Violates FIDIC Rate Card (15% Max)",
          verbatim_excerpt:
            "Contractor Overhead & Profit at 25%: AED 105,000.00 on direct cost.",
          commercial_impact:
            "Claims AED 42,000 in excess markup over the standard FIDIC allowable 10% overhead + 5% profit (15% total = AED 63,000).",
          policy_or_threshold_breached: "FIDIC Sub-Clause 13.3: Markups on variation orders strictly limited to 15%.",
          recommended_action: "Adjust variation markup to 15% (deducting AED 42,000 from claimed total).",
          suggested_redline:
            "REVISE: 'Reduce contractor markup from 25% (AED 105,000) to 15% (AED 63,000) in compliance with FIDIC rate schedule.'",
          financial_exposure: 42000,
          exposure_rating: "MEDIUM",
          accepted: false,
        },
      ],
      mandatory_action_items: [
        "Reduce variation markup from 25% to 15% (saving AED 42,000).",
        "Clarify perimeter firestopping rate card before executing cladding swap.",
      ],
    } as ConstructionAuditResponse,
  },
];

// ==============================================================================
// 3. COI & INSURANCE COMPLIANCE PRESETS
// ==============================================================================
export const COI_PRESETS = [
  {
    id: "coi-acord-25",
    title: "ACORD 25 Subcontractor & Fit-Out COI",
    subtitle: "Structural Drylining & MEP Package",
    currency: "USD",
    contract_standard: "AIA",
    documentText: `ACORD CERTIFICATE OF LIABILITY INSURANCE
DATE: 11/15/2026
PRODUCER: Horizon Risk & Insurance Brokers Inc., New York, NY
INSURED: Titan Interior Drylining & MEP LLC
PROJECT: Skyline Commercial Tower & Fit-Out — Phase II

COVERAGES:
COMMERCIAL GENERAL LIABILITY (CGL):
Policy Number: GL-NYC-889912
Effective Date: 05/15/2023 | Expiration Date: 05/15/2024
Limits:
- Each Occurrence: $1,000,000
- Damage to Rented Premises: $100,000
- General Aggregate: $2,000,000
- Products - Comp/Op Aggregate: $2,000,000

AUTOMOBILE LIABILITY:
Any Auto: $1,000,000 Combined Single Limit

EXCESS / UMBRELLA LIABILITY:
Policy Number: UMB-NYC-442211
Effective Date: 01/01/2026 | Expiration Date: 01/01/2027
Limits:
- Each Occurrence: $2,000,000
- Aggregate: $2,000,000

WORKERS COMPENSATION AND EMPLOYERS' LIABILITY:
Statutory Limits: Yes
E.L. Each Accident: $1,000,000

DESCRIPTION OF OPERATIONS / SPECIAL PROVISIONS:
Certificate holder is named as interested party. Ongoing operations only.`,
    initialAudit: {
      audit_id: "AUDIT-COI-ACORD25",
      doc_type: "coi_compliance",
      currency: "USD",
      contract_standard: "AIA",
      project_reference: "Skyline Commercial Tower & Fit-Out — Phase II",
      audit_timestamp: "2026-11-27T12:00:00Z",
      overall_risk_score: 88,
      risk_grade: "CRITICAL_RISK (D)",
      compliance_status: "REJECTED_NON_COMPLIANT",
      site_clearance_verdict: "Hold Mobilization",
      executive_summary:
        "Subcontractor insurance audit flagged 4 non-compliant items. Verdict: **Hold Mobilization**. General Liability policy shows expired coverage date (lapsed 05/15/2024), Umbrella coverage is $2M vs $5M required, and mandatory Additional Insured (CG 20 10 / CG 20 37) and Waiver of Subrogation endorsements are missing.",
      workflow_metrics: {
        general_liability_listed: true,
        gl_occurrence_limit: 1000000.0,
        gl_aggregate_limit: 2000000.0,
        umbrella_liability_listed: true,
        umbrella_limit: 2000000.0,
        additional_insured_endorsed: false,
        waiver_of_subrogation_endorsed: false,
        expired_policy_dates_found: ["2024-05-15"],
      },
      findings: [
        {
          finding_id: "COI-EXP-01",
          category: "EXPIRED_POLICY",
          severity: "CRITICAL",
          issue_title: "Expired General Liability Policy Date Detected (05/15/2024)",
          verbatim_excerpt:
            "Effective Date: 05/15/2023 | Expiration Date: 05/15/2024",
          commercial_impact:
            "Trade is attempting to mobilize with a lapsed Commercial General Liability policy. Zero coverage is active for bodily injury or catastrophic water damage on site.",
          policy_or_threshold_breached: "Site Rule: Continuous active insurance coverage throughout active construction is strictly mandatory.",
          recommended_action: "Bar gate access and issue immediate stop-work notification until active 2026–2027 certificate is delivered.",
          financial_exposure: 2000000,
          exposure_rating: "HIGH",
          accepted: false,
        },
        {
          finding_id: "COI-UMB-01",
          category: "INSURANCE_DEFICIENCY",
          severity: "CRITICAL",
          issue_title: "Umbrella / Excess Liability Coverage Deficit ($2M Listed vs $5M Required)",
          verbatim_excerpt:
            "Excess / Umbrella Limits: Each Occurrence: $2,000,000, Aggregate: $2,000,000",
          commercial_impact:
            "A $2M umbrella leaves a $3,000,000 coverage gap. If high-rise structural scaffolding fails or fire sprinkler pipe ruptures, damages drop directly onto the builder's policy.",
          policy_or_threshold_breached: "Subcontract Insurance Schedule: Minimum $5,000,000 Umbrella / Excess Liability required.",
          recommended_action: "Require trade broker to bind excess liability policy meeting the $5,000,000 threshold.",
          financial_exposure: 3000000,
          exposure_rating: "HIGH",
          accepted: false,
        },
        {
          finding_id: "COI-AI-01",
          category: "INSURANCE_DEFICIENCY",
          severity: "CRITICAL",
          issue_title: "Missing Additional Insured & Primary/Non-Contributory Endorsement",
          verbatim_excerpt:
            "Certificate holder is named as interested party. Ongoing operations only.",
          commercial_impact:
            "General Contractor and Owner are not endorsed as Additional Insured on ongoing and completed operations. Insurer will refuse legal defense fees in third-party lawsuits.",
          policy_or_threshold_breached: "Contract Mandate: Additional Insured endorsement via ISO CG 20 10 and CG 20 37 on a primary & non-contributory basis.",
          recommended_action: "Reject certificate until broker attaches standard CG 20 10 & CG 20 37 endorsements.",
          financial_exposure: 500000,
          exposure_rating: "MEDIUM",
          accepted: false,
        },
        {
          finding_id: "COI-WOS-01",
          category: "INSURANCE_DEFICIENCY",
          severity: "HIGH",
          issue_title: "Missing Waiver of Subrogation Across General Liability and Workers' Comp",
          verbatim_excerpt: "Waiver of subrogation not indicated.",
          commercial_impact:
            "Allows trade contractor's insurer to pay worker injury benefits and immediately sue the General Contractor for full indemnification.",
          policy_or_threshold_breached: "Subcontract Clause 16.3: Full Waiver of Subrogation mandatory in favor of Contractor and Owner.",
          recommended_action: "Require certificate endorsement confirming Waiver of Subrogation.",
          financial_exposure: 250000,
          exposure_rating: "MEDIUM",
          accepted: false,
        },
      ],
      mandatory_action_items: [
        "Issue gate notice: **Hold Mobilization** until active renewed 2026–2027 certificate is provided.",
        "Require broker endorsement for $5,000,000 Umbrella / Excess liability limit.",
        "Obtain executed CG 20 10 / CG 20 37 Additional Insured and Waiver of Subrogation endorsements.",
      ],
    } as ConstructionAuditResponse,
  },
];

// ==============================================================================
// 4. PAY APPS & DRAW RELEASES PRESETS (AIA G702 / G703 SOV)
// ==============================================================================
export const PAY_APP_PRESET: PayAppAuditResult = {
  audit_id: "AUDIT-PAYAPP-DRAW06",
  project_name: "Skyline Commercial Tower & Fit-Out — Phase II",
  currency: "USD",
  contract_standard: "AIA",
  application_number: 6,
  period_ending: "2026-11-30",
  contract_sum: 1540000.0,
  formatted_contract_sum: "$1,540,000.00",
  total_scheduled_value: 1540000.0,
  formatted_total_scheduled_value: "$1,540,000.00",
  total_previous_billed: 790000.0,
  total_current_billed: 315000.0,
  formatted_total_current_billed: "$315,000.00",
  total_materials_stored: 0.0,
  total_billed_to_date: 1105000.0,
  formatted_total_billed_to_date: "$1,105,000.00",
  percent_complete: 71.75,
  retention_rate_pct: 10.0,
  current_retention_withheld: 31500.0,
  formatted_current_retention_withheld: "$31,500.00",
  total_retention_withheld: 110500.0,
  net_payment_recommended: 258500.0,
  formatted_net_payment_recommended: "$258,500.00",
  overbilling_detected: true,
  overbilled_amount: 25000.0,
  formatted_overbilled_amount: "$25,000.00",
  missing_lien_waiver: false,
  compliance_status: "APPROVED_AS_NOTED_WITHHOLDINGS",
  duckdb_query_metrics: {
    total_sov_lines_queried: 4,
    overbilled_lines_count: 1,
    frontloaded_lines_count: 1,
    currency: "USD",
    duckdb_sql_execution: "IN_MEMORY_ISOLATED",
  },
  line_item_variances: [
    {
      item_number: "03-100",
      description: "Structural Concrete Core & Post-Tensioned Rebar",
      scheduled_value: 650000.0,
      previous_billed: 350000.0,
      current_billed: 150000.0,
      materials_stored: 0.0,
      total_billed_to_date: 500000.0,
      balance_to_finish: 150000.0,
      billed_pct: 76.92,
      claimed_completed_pct: 77.0,
      overbilled_amount: 0.0,
      formatted_overbilled_amount: "$0.00",
      variance_status: "COMPLIANT",
      variance_notes: "Line item billing matches approved scheduled value and field progress.",
    },
    {
      item_number: "05-200",
      description: "Metal Roof Decking & Joist Placement",
      scheduled_value: 280000.0,
      previous_billed: 220000.0,
      current_billed: 85000.0,
      materials_stored: 0.0,
      total_billed_to_date: 305000.0,
      balance_to_finish: -25000.0,
      billed_pct: 108.93,
      claimed_completed_pct: 100.0,
      overbilled_amount: 25000.0,
      formatted_overbilled_amount: "$25,000.00",
      variance_status: "CRITICAL_OVERBILLING",
      variance_notes: "Item is overbilled by $25,000.00 (108.9% of scheduled value). Requires Change Order or credit withholding.",
    },
    {
      item_number: "09-300",
      description: "Architectural Millwork & Wall Paneling",
      scheduled_value: 190000.0,
      previous_billed: 40000.0,
      current_billed: 75000.0,
      materials_stored: 0.0,
      total_billed_to_date: 115000.0,
      balance_to_finish: 75000.0,
      billed_pct: 60.53,
      claimed_completed_pct: 32.0,
      overbilled_amount: 0.0,
      formatted_overbilled_amount: "$0.00",
      variance_status: "FRONT_LOADED_BILLING",
      variance_notes: "Front-loaded: Billed 60.5% vs actual field completion 32.0%. Withhold advance until inspection.",
    },
    {
      item_number: "26-100",
      description: "Main Switchboard Setting & Primary Busway",
      scheduled_value: 420000.0,
      previous_billed: 180000.0,
      current_billed: 90000.0,
      materials_stored: 0.0,
      total_billed_to_date: 270000.0,
      balance_to_finish: 150000.0,
      billed_pct: 64.29,
      claimed_completed_pct: 65.0,
      overbilled_amount: 0.0,
      formatted_overbilled_amount: "$0.00",
      variance_status: "COMPLIANT",
      variance_notes: "Line item billing matches approved scheduled value.",
    },
  ],
  audit_flags: [
    "Line 05-200 (Metal Roof Decking): Overbilled by $25,000.00 (108.9% of scheduled value).",
    "Line 09-300 (Architectural Millwork): Billed 60.5% exceeds field completion (32.0%).",
    "10% Contract Retainage ($31,500.00) verified and withheld from current gross billing.",
    "Conditional Progress Lien Waiver attached and verified.",
  ],
  commercial_recommendations: [
    "Deduct $25,000.00 in unapproved overbillings on Line 05-200 from current certification voucher.",
    "Require field inspection verification for front-loaded millwork on Line 09-300 before approving next cycle.",
    "Recommend Net Certified Payment of $258,500.00 ($315,000 current - $31,500 retainage - $25,000 overbilling).",
  ],
};
