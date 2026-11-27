import { ContractAuditResult, TenderLineItem, MarginCheckResult } from './types';

export const SAMPLE_CONTRACT_TEXT = `COMMERCIAL SOLAR EPC SUBCONTRACT AGREEMENT
PROJECT: High-Desert 15MWdc Utility-Scale Solar PV Installation
GENERAL CONTRACTOR: Apex Commercial Constructors LLC
SUBCONTRACTOR: SunShield Energy Systems Inc.
DATE OF AGREEMENT: November 20, 2026

ARTICLE 1: SCOPE OF SUBCONTRACT WORK
1.1 Subcontractor shall furnish all labor, supervision, specialized tools, and tooling necessary for the turnkey mechanical installation of 24,000 Tier-1 bifacial photovoltaic (PV) modules, single-axis tracker torque-tube assembly, and 1500V DC underground feeder collection systems in strict conformity with Project Specifications Rev 4.
1.2 The Contract Price is $1,850,000.00 fixed lump sum, subject only to authorized written Change Orders executed prior to work execution.

ARTICLE 8: PAYMENT TERMS, RETAINAGE, AND PAY-WHEN-PAID TRAPS
8.1 Monthly Progress Payments: Contractor shall pay Subcontractor monthly billings within forty-five (45) days after Contractor receives payment from Owner.
8.2 Retainage: Contractor shall withhold ten percent (10%) retainage from each progress draw. Said retainage shall be held until final acceptance of the entire 15MW facility by Owner and final release of all Owner liens.
8.3 Pay-When-Paid Condition Precedent: Receipt of payment by Contractor from Owner shall be an express condition precedent to Contractor's obligation to disburse any progress or retainage payment to Subcontractor. Subcontractor explicitly assumes the financial credit risk of Owner non-payment or insolvency.

ARTICLE 14: SCHEDULE, DELAYS, AND LIQUIDATED DAMAGES EXPOSURE
14.1 Time is of the strict essence for all Intermediate Milestones and Substantial Completion.
14.2 Mechanical Completion Date: September 30, 2026. Substantial Completion Date: October 31, 2026.
14.3 Liquidated Damages: If Subcontractor fails to achieve Mechanical Completion or Substantial Completion on or before the Scheduled Completion Dates, Subcontractor shall pay to Contractor liquidated damages in the amount of $5,000.00 per calendar day for each and every calendar day of delay.
14.4 Uncapped Exposure: Liquidated damages shall accrue daily without notice and SHALL NOT BE SUBJECT TO ANY MAXIMUM FINANCIAL CAP, PERCENTAGE CEILING, OR LIMITATION OF LIABILITY.
14.5 Weather and Site Delays: Rain delays, extreme wind days preventing module flying, or ground saturation shall not constitute excusable delays unless formally approved in writing forty-eight (48) hours in advance by Owner's Independent Engineer.

ARTICLE 17: BROAD-FORM INDEMNIFICATION AND CONSEQUENTIAL DAMAGES
17.1 Indemnification: To the maximum extent permitted by law, Subcontractor shall defend, indemnify, and hold harmless Contractor, Project Owner, and Financing Lenders from and against all liabilities, claims, lawsuits, and defense costs arising out of the Work, regardless of whether caused in whole or in part by the negligence, strict liability, or fault of Contractor.
17.2 Consequential Damages Asymmetry: Subcontractor waives all claims for lost profits, overhead absorption, and consequential damages against Contractor. However, Contractor reserves all rights to pass through Owner lost power purchase agreement (PPA) revenues and utility tariff penalties against Subcontractor.

ARTICLE 22: GEOTECHNICAL AND DIFFERING SITE CONDITIONS
22.1 Site Investigation: Subcontractor represents it has thoroughly examined the 120-acre project parcel. Subcontractor disclaims all rights to claim additional compensation or schedule extensions arising from subsurface rock, boulders, hardpan refusal, or buried debris.
22.2 Refusal and Pre-Drilling: In the event driven steel H-piles encounter subsurface refusal prior to 10-foot embedment, Subcontractor shall provide hydraulic rock drilling rigs and steel casings at its sole expense without any adjustment to the Subcontract Sum.

ARTICLE 26: UTILITY INTERCONNECTION AND WITNESS TESTING
26.1 Subcontractor shall coordinate with Regional Transmission Operator (RTO) and Local Electric Utility during 34.5kV substation witness testing and anti-islanding verification.
26.2 Subcontractor warrants all equipment and labor for two (2) years following Utility Energization Permission to Operate (PTO), irrespective of whether OEM equipment manufacturer warranties have expired.`;

export const SAMPLE_BOQ_ITEMS: TenderLineItem[] = [
  {
    item_code: "SOLAR-RACK-01",
    trade_discipline: "Solar Mechanical / Structural",
    scope_description: "Ground-mount racking pile driving, torque tube alignment & tracker motor mounting",
    unit_of_measure: "pile",
    estimated_quantity: 4800,
    tender_unit_rate: 34.50 // Underpriced vs $55.00 baseline!
  },
  {
    item_code: "SOLAR-MOD-01",
    trade_discipline: "Solar Mechanical",
    scope_description: "Bifacial 600W+ PV module mechanical placement, torque-marking & string DC clipping",
    unit_of_measure: "Wdc",
    estimated_quantity: 15000000,
    tender_unit_rate: 0.071 // Compressed margin vs $0.082 baseline
  },
  {
    item_code: "SOLAR-DC-01",
    trade_discipline: "Solar Electrical Balance of System (EBOS)",
    scope_description: "1500V DC underground trenching (36-inch depth), sand encasement & direct-burial cable pull",
    unit_of_measure: "linear_ft",
    estimated_quantity: 42000,
    tender_unit_rate: 22.00 // Underpriced vs $36.00 baseline!
  },
  {
    item_code: "SOLAR-INV-01",
    trade_discipline: "Solar Electrical Balance of System (EBOS)",
    scope_description: "Central inverter skid rigging, seismic bolting, DC combiner termination & auxiliary feeds",
    unit_of_measure: "inverter_unit",
    estimated_quantity: 6,
    tender_unit_rate: 5100.00 // Healthy margin vs $4850.00 baseline
  },
  {
    item_code: "SOLAR-MV-01",
    trade_discipline: "Substation & Medium Voltage",
    scope_description: "34.5kV MV step-up transformer setting, high-voltage stress cone cold-shrink terminations",
    unit_of_measure: "transformer_unit",
    estimated_quantity: 3,
    tender_unit_rate: 8900.00 // Severe risk vs $11200.00 baseline
  },
  {
    item_code: "COMM-COMMIS-01",
    trade_discipline: "Testing & Commissioning",
    scope_description: "NETA accredited high-voltage testing, protective relay calibration & energization witnessing",
    unit_of_measure: "day",
    estimated_quantity: 14,
    tender_unit_rate: 4200.00 // Below minimum acceptable rate ($4500)
  }
];

export const INITIAL_AUDIT_DATA: ContractAuditResult = {
  project_reference: "15MWdc High-Desert Solar Farm Subcontract",
  audit_timestamp: "2026-11-20T12:00:00Z",
  total_pages_scanned: 3,
  faiss_chunks_indexed: 14,
  overall_contract_risk_score: 84,
  commercial_exposure_grade: "CRITICAL_RISK (D)",
  liquidated_damages_daily_exposure: "$5,000 / calendar day (Uncapped)",
  pay_when_paid_traps_detected: 2,
  uncapped_liability_detected: true,
  executive_commercial_summary: "Commercial tender audit flagged severe contractual imbalances in the 15MW solar subcontract. The agreement shifts general contractor credit risk to the subcontractor via an explicit pay-if-paid condition precedent, enforces uncapped liquidated damages of $5,000 per calendar day, disclaims geotechnical rock refusal risks, and binds the subcontractor to utility interconnection delays outside its control. Immediate redlines must be issued prior to commercial signature.",
  red_flag_clauses: [
    {
      clause_id: "Clause 14.4",
      clause_title: "Uncapped Liquidated Damages for Delay (Zero Liability Ceiling)",
      risk_category: "LIQUIDATED_DAMAGES",
      severity: "CRITICAL",
      verbatim_excerpt: "Liquidated damages shall accrue daily without notice and SHALL NOT BE SUBJECT TO ANY MAXIMUM FINANCIAL CAP, PERCENTAGE CEILING, OR LIMITATION OF LIABILITY.",
      commercial_risk_analysis: "Exposes subcontractor to catastrophic balance-sheet wipeout. A 60-day delay caused by equipment shipping or utility witness scheduling would generate $300,000 in direct backcharges with no contractual ceiling.",
      estimated_financial_exposure: "$5,000/day uncapped (potential 100% contract erosion)",
      recommended_redline: "STRIKE: 'SHALL NOT BE SUBJECT TO ANY MAXIMUM FINANCIAL CAP'\nINSERT: 'Liquidated damages under this Section shall be Contractor\\'s sole and exclusive delay remedy and shall be capped at an aggregate maximum not to exceed five percent (5%) of the Subcontract Value ($92,500.00).'"
    },
    {
      clause_id: "Clause 8.3",
      clause_title: "Pay-When-Paid Express Condition Precedent (Credit Insolvency Shift)",
      risk_category: "PAY_WHEN_PAID",
      severity: "CRITICAL",
      verbatim_excerpt: "Receipt of payment by Contractor from Owner shall be an express condition precedent to Contractor's obligation to disburse any progress or retainage payment to Subcontractor. Subcontractor explicitly assumes the financial credit risk of Owner non-payment or insolvency.",
      commercial_risk_analysis: "Transforms subcontractor into an involuntary project financier. If the Owner withholds funds due to disputes with civil or foundation trades, this subcontractor receives zero payment despite flawless solar electrical execution.",
      estimated_financial_exposure: "Indefinite freeze on $1,850,000 in billings and $185,000 retainage",
      recommended_redline: "STRIKE: 'express condition precedent to Contractor\\'s obligation to disburse any progress or retainage payment'\nINSERT: 'Contractor shall pay Subcontractor within thirty (30) days of invoice approval. Receipt of payment from Owner defines the timing of payment, not to exceed forty-five (45) days from invoice submission regardless of Owner payment status.'"
    },
    {
      clause_id: "Clause 17.1",
      clause_title: "Broad-Form Indemnification for Contractor Contributory Negligence",
      risk_category: "INDEMNITY_IMBALANCE",
      severity: "CRITICAL",
      verbatim_excerpt: "Subcontractor shall defend, indemnify, and hold harmless Contractor, Project Owner, and Financing Lenders from and against all liabilities... regardless of whether caused in whole or in part by the negligence, strict liability, or fault of Contractor.",
      commercial_risk_analysis: "Forces subcontractor\\'s commercial general liability (CGL) policy to cover accidents caused directly by general contractor crane operators or safety supervisors. Broad-form indemnity is void as against public policy in many jurisdictions and uninsurable under standard ISO forms.",
      estimated_financial_exposure: "Uninsurable defense obligations and direct exposure to third-party tort claims",
      recommended_redline: "STRIKE: 'regardless of whether caused in whole or in part by the negligence, strict liability, or fault of Contractor'\nINSERT: 'only to the extent caused by the negligent acts, errors, or willful misconduct of Subcontractor, its employees, or lower-tier agents. In no event shall Subcontractor indemnify Contractor for Contractor\\'s own negligence or fault.'"
    },
    {
      clause_id: "Clause 17.2",
      clause_title: "Asymmetric Consequential Damages Waiver (Lost PPA Revenue Exposure)",
      risk_category: "UNCAPPED_LIABILITY",
      severity: "HIGH",
      verbatim_excerpt: "Subcontractor waives all claims for lost profits, overhead absorption, and consequential damages... However, Contractor reserves all rights to pass through Owner lost power purchase agreement (PPA) revenues and utility tariff penalties.",
      commercial_risk_analysis: "Subcontractor waives its right to delay overhead, while the General Contractor can pass through volatile PPA generation penalties ($10,000+/day during peak summer solar irradiance).",
      estimated_financial_exposure: "Pass-through PPA damages exceeding hundreds of thousands of dollars",
      recommended_redline: "STRIKE: 'However, Contractor reserves all rights to pass through Owner lost power purchase agreement (PPA) revenues'\nINSERT: 'Both Contractor and Subcontractor mutually waive all claims for consequential, indirect, special, or lost-generation damages, including lost PPA revenue or power curtailment penalties.'"
    }
  ],
  missing_scope_gaps: [
    {
      gap_id: "GAP-01",
      trade_discipline: "Geotechnical / Civil Racking",
      missing_scope_title: "Subsurface Rock Refusal & Hydraulic Pre-Drilling Exclusion Omitted",
      severity: "CRITICAL",
      exposure_rationale: "Clause 22.2 forces Subcontractor to pay for rock drilling rigs if driven piles hit hardpan rock. In high-desert terrain, rock refusal occurs on 15% to 35% of pile locations, causing $80,000 to $250,000 in unbudgeted drilling and casing expenses.",
      contractual_qualification_fix: "Submit Tender Qualification: 'Bid price is based on standard pile driving into unconsolidated soil. Refusal is defined as penetration < 2 inches per 10 blows. Rock pre-drilling, coring, or hole grouting shall be billed as an additive unit rate of $95.00 per pre-drilled pile hole.'"
    },
    {
      gap_id: "GAP-02",
      trade_discipline: "Solar Electrical Balance of System (EBOS)",
      missing_scope_title: "Utility Witness Testing & Grid Telemetry Demarcation Ambiguity",
      severity: "HIGH",
      exposure_rationale: "Clause 26.1 assigns utility coordination to Subcontractor without defining completion boundaries. Utility witness testing routinely experiences multi-month delays due to grid operator schedule backlog, leaving subcontractor crews on standby.",
      contractual_qualification_fix: "Submit Tender Qualification: 'Subcontractor scope of work terminates upon cold commissioning and successful NETA testing up to 34.5kV MV terminations. Standby technician support during utility witness testing billed at $1,650.00 per day per two-man crew.'"
    },
    {
      gap_id: "GAP-03",
      trade_discipline: "Procurement & Equipment Supply Chain",
      missing_scope_title: "Medium Voltage Transformer & Switchgear Lead-Time Escalation",
      severity: "HIGH",
      exposure_rationale: "High-voltage padmount transformers face global factory lead times of 52+ weeks. If Owner or GC delays equipment submittal approvals, subcontractor faces delay damages under Clause 14.",
      contractual_qualification_fix: "Submit Tender Qualification: 'Subcontractor milestone schedule is contingent upon receipt of Owner-approved equipment submittals within ten (10) business days. Any factory delivery delay for MV transformers or MV switchgear shall automatically grant day-for-day schedule extensions.'"
    }
  ],
  negotiation_priority_matrix: [
    {
      priority: 1,
      issue: "Insert 5% ($92.5k) Aggregate Cap on Liquidated Damages (Clause 14.4)",
      negotiation_leverage: "VERY_HIGH",
      action: "Non-negotiable commercial dealbreaker. Refuse signing without liability cap."
    },
    {
      priority: 2,
      issue: "Strike Pay-If-Paid Condition Precedent (Clause 8.3)",
      negotiation_leverage: "HIGH",
      action: "Replace with standard 30-day pay-when-paid timeline with 45-day backstop."
    },
    {
      priority: 3,
      issue: "Attach Rock Refusal & Pre-Drilling Unit Rate Addendum (Clause 22.2)",
      negotiation_leverage: "HIGH",
      action: "Exclude rock drilling from lump sum; mandate $95/hole change order rate."
    },
    {
      priority: 4,
      issue: "Mutualize Consequential Damages Waiver & Strike PPA Pass-Through (Clause 17.2)",
      negotiation_leverage: "MEDIUM",
      action: "Demand bilateral waiver of all lost generation and utility power penalties."
    }
  ]
};
