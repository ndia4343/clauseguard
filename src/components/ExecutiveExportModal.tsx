"use client";

import React from "react";
import {
  ConstructionAuditResponse,
  PayAppAuditResult,
  WorkflowModule,
  CurrencyCode,
} from "@/lib/types";
import { ClauseGuardLogo } from "./ClauseGuardLogo";
import { formatCurrencyValue, localizeCurrencyText } from "@/lib/constructionPresets";
import { calculateDynamicHoursSaved } from "@/lib/telemetryHelper";
import { SafeRedlineView } from "./SafeRedlineView";
import { Printer, X } from "lucide-react";

interface ExecutiveExportModalProps {
  isOpen: boolean;
  onClose: () => void;
  auditData: ConstructionAuditResponse;
  payAppData?: PayAppAuditResult;
  module: WorkflowModule;
  currency: CurrencyCode | string;
  projectName: string;
  isCleared?: boolean;
  docTextLength?: number;
}

export function ExecutiveExportModal({
  isOpen,
  onClose,
  auditData,
  payAppData,
  module,
  currency,
  projectName,
  isCleared = false,
  docTextLength = 0,
}: ExecutiveExportModalProps) {
  if (!isOpen) return null;

  const handlePrint = () => {
    window.print();
  };

  const findings = isCleared ? [] : auditData.findings || [];
  const acceptedCount = findings.filter((f) => f.accepted || f.director_signed_off).length;
  const totalExposure = findings
    .filter((f) => !f.accepted && !f.director_signed_off)
    .reduce((acc, f) => acc + (f.financial_exposure || 0), 0);

  const payAppLines = !isCleared ? payAppData?.line_item_variances || [] : [];
  const hasContent =
    !isCleared && (findings.length > 0 || docTextLength > 0 || payAppLines.length > 0);

  const hoursTelemetry = calculateDynamicHoursSaved(
    module === "pay_application" ? Math.max(findings.length, payAppLines.length) : findings.length,
    docTextLength,
    !hasContent
  );

  const loc = (text?: string | null) =>
    localizeCurrencyText(text, auditData.currency, String(currency));

  const getCleanStatus = (score: number) => {
    if (!hasContent) return "Status: Awaiting Document";
    if (score >= 90) return "Status: Low Commercial Risk";
    if (score >= 75) return "Status: Moderate Commercial Risk";
    return "Status: High Commercial Risk";
  };

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-charcoal-900/60 backdrop-blur-sm flex items-center justify-center p-4 print:static print:inset-auto print:bg-white print:p-0 print:block print:overflow-visible">
      <div className="bg-white rounded-xl shadow-2xl border border-stone-200 max-w-4xl w-full max-h-[90vh] flex flex-col overflow-hidden print:max-w-none print:max-h-none print:rounded-none print:shadow-none print:border-none print:overflow-visible print:block">
        {/* Modal Controls Bar (Hidden during print) */}
        <div className="p-3 bg-stone-50 border-b border-stone-200 flex items-center justify-between no-print">
          <span className="text-xs font-mono font-bold uppercase tracking-wider text-charcoal-900">
            Executive Contract Risk Brief — Printable Dossier
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handlePrint}
              className="px-3 py-1.5 rounded text-xs font-mono font-bold bg-charcoal-900 text-white hover:bg-charcoal-800 flex items-center gap-1.5 transition-all shadow-sm"
            >
              <Printer className="w-3.5 h-3.5 text-gold-400" />
              <span>Print / Save PDF</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded text-stone-400 hover:text-charcoal-900 hover:bg-stone-200 transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Printable Executive Dossier Content */}
        <div className="p-8 overflow-y-auto space-y-5 text-charcoal-900 font-sans print:p-0 print:overflow-visible print:space-y-4">
          {/* Header */}
          <div className="flex items-start justify-between pb-3.5 border-b-2 border-[#1E2022] print:break-inside-avoid">
            <div>
              <ClauseGuardLogo size="md" variant="light" showSubtitle={false} />
              <div className="mt-1 text-[11px] font-mono text-stone-500 uppercase tracking-wider">
                Commercial Construction &amp; Fit-Out Contract Control
              </div>
            </div>

            <div className="text-right text-xs font-mono space-y-0.5">
              <div className="font-bold text-charcoal-900">
                AUDIT ID: {auditData.audit_id || "CO-2026-EXP"}
              </div>
              <div className="text-stone-500">
                Date: {new Date().toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" })}
              </div>
              <div className="text-stone-500">
                Standard: {auditData.contract_standard || "AIA Document Series"}
              </div>
              <div className="font-bold text-charcoal-900">
                Currency: {currency}
              </div>
            </div>
          </div>

          {/* Project & Overview Metadata */}
          <div className="bg-stone-50 p-3.5 rounded-lg border border-stone-200 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono print:break-inside-avoid">
            <div>
              <span className="text-[10px] text-stone-500 uppercase block">Project Name</span>
              <span className="font-bold text-charcoal-900">{projectName}</span>
            </div>
            <div>
              <span className="text-[10px] text-stone-500 uppercase block">Audit Workflow</span>
              <span className="font-bold text-charcoal-900 capitalize">
                {module.replace(/_/g, " ")}
              </span>
            </div>
            <div>
              <span className="text-[10px] text-stone-500 uppercase block">Compliance Verdict</span>
              <span className="font-bold text-charcoal-900">
                {!hasContent
                  ? "Awaiting Document"
                  : auditData.site_clearance_verdict || auditData.compliance_status.replace(/_/g, " ")}
              </span>
            </div>
            <div>
              <span className="text-[10px] text-stone-500 uppercase block">Compliance Rating</span>
              <span className="font-bold text-charcoal-900">
                {!hasContent
                  ? "— / 100 (Awaiting Document)"
                  : `${auditData.overall_risk_score}/100 (${getCleanStatus(auditData.overall_risk_score)})`}
              </span>
            </div>
          </div>

          {/* Executive Summary */}
          <div className="print:break-inside-avoid">
            <h3 className="text-xs font-bold font-mono uppercase tracking-wider text-charcoal-900 mb-1.5">
              Commercial Risk Summary
            </h3>
            <p className="text-xs text-charcoal-800 leading-relaxed bg-white p-3 rounded border border-stone-200">
              {loc(auditData.executive_summary)}
            </p>
          </div>

          {/* Key Telemetry Metrics */}
          <div className="grid grid-cols-3 gap-3 text-center print:break-inside-avoid">
            <div className="p-3 rounded bg-stone-50 border border-stone-200">
              <span className="text-[10px] font-mono uppercase text-stone-500 block">
                Active Exposure at Risk
              </span>
              <span className="text-lg font-bold font-mono text-[#C83E3B] tabular-nums">
                {formatCurrencyValue(totalExposure, currency)}
              </span>
            </div>
            <div className="p-3 rounded bg-stone-50 border border-stone-200">
              <span className="text-[10px] font-mono uppercase text-stone-500 block">
                Provisions Flagged / Approved
              </span>
              <span className="text-lg font-bold font-mono text-charcoal-900 tabular-nums">
                {findings.length} Flagged / {acceptedCount} Approved
              </span>
            </div>
            <div className="p-3 rounded bg-stone-50 border border-stone-200">
              <span className="text-[10px] font-mono uppercase text-stone-500 block">
                Estimator Hours Saved
              </span>
              <span className="text-lg font-bold font-mono text-[#2E7D5B] tabular-nums">
                {hoursTelemetry.hoursSavedText}
              </span>
            </div>
          </div>

          {/* Pay Application SOV Valuation Summary (when Pay App module is active) */}
          {module === "pay_application" && payAppData && payAppLines.length > 0 && (
            <div className="space-y-2.5 print:break-inside-avoid">
              <h3 className="text-xs font-bold font-mono uppercase tracking-wider text-charcoal-900">
                AIA G702 / G703 Billing &amp; Schedule of Values Summary (Draw #{String(payAppData.application_number).padStart(2, "0")})
              </h3>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs font-mono">
                <div className="p-2.5 rounded bg-stone-50 border border-stone-200">
                  <span className="text-[10px] text-stone-500 uppercase block">Scheduled Sum</span>
                  <span className="font-bold text-charcoal-900 tabular-nums">
                    {formatCurrencyValue(payAppData.total_scheduled_value, currency)}
                  </span>
                </div>
                <div className="p-2.5 rounded bg-stone-50 border border-stone-200">
                  <span className="text-[10px] text-stone-500 uppercase block">Current Draw</span>
                  <span className="font-bold text-charcoal-900 tabular-nums">
                    {formatCurrencyValue(payAppData.total_current_billed, currency)}
                  </span>
                </div>
                <div className="p-2.5 rounded bg-stone-50 border border-stone-200">
                  <span className="text-[10px] text-stone-500 uppercase block">Retainage ({payAppData.retention_rate_pct}%)</span>
                  <span className="font-bold text-amber-800 tabular-nums">
                    {formatCurrencyValue(payAppData.current_retention_withheld, currency)}
                  </span>
                </div>
                <div className="p-2.5 rounded bg-stone-50 border border-stone-200">
                  <span className="text-[10px] text-stone-500 uppercase block">Net Certified</span>
                  <span className="font-bold text-[#2E7D5B] tabular-nums">
                    {formatCurrencyValue(payAppData.net_payment_recommended, currency)}
                  </span>
                </div>
              </div>
            </div>
          )}

          {/* Flagged Clauses & Redlines List */}
          <div>
            <h3 className="text-xs font-bold font-mono uppercase tracking-wider text-charcoal-900 mb-2">
              Specific Provisions &amp; Proposed Contract Amendments
            </h3>

            {findings.length === 0 ? (
              <div className="p-4 rounded border border-stone-200 bg-stone-50 text-xs font-mono text-stone-500 text-center print:break-inside-avoid">
                No flagged contract provisions in active queue.
              </div>
            ) : (
              <div className="space-y-3 print:space-y-2.5">
                {findings.map((f, i) => (
                  <div
                    key={f.finding_id || i}
                    className="p-3 rounded border border-stone-200 bg-white text-xs space-y-1.5 print:break-inside-avoid card-print"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <span className="font-bold text-charcoal-900">
                        {i + 1}. {loc(f.issue_title)}
                      </span>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {typeof f.financial_exposure === "number" && f.financial_exposure > 0 && (
                          <span
                            className={`font-mono text-[10px] font-bold px-1.5 py-0.5 rounded border tabular-nums ${
                              f.accepted || f.director_signed_off
                                ? "bg-stone-50 text-stone-500 border-stone-200 line-through"
                                : "bg-crimson-50 text-[#C83E3B] border-crimson-200"
                            }`}
                          >
                            {formatCurrencyValue(f.financial_exposure, currency)}
                          </span>
                        )}
                        <span className="font-mono text-[10px] font-bold px-1.5 py-0.5 rounded bg-stone-100 border border-stone-200">
                          {f.severity}
                        </span>
                      </div>
                    </div>

                    {f.verbatim_excerpt && (
                      <div className="text-[11px] font-mono text-stone-600 italic bg-stone-50 p-2 rounded border border-stone-100">
                        &ldquo;{f.verbatim_excerpt}&rdquo;
                      </div>
                    )}

                    <div className="text-xs text-charcoal-700">
                      <strong className="text-charcoal-900">Commercial Concern: </strong>
                      {loc(f.commercial_impact)}
                    </div>

                    {f.suggested_redline && (
                      <div className="mt-1 text-xs p-2 rounded bg-stone-50 border border-stone-200 font-sans">
                        <strong className="text-stone-700 text-[10px] uppercase font-mono block mb-0.5">
                          Proposed Contract Amendment:
                        </strong>
                        <SafeRedlineView redlineText={loc(f.suggested_redline)} />
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Commercial Director Sign-Off Block */}
          <div className="pt-5 border-t-2 border-stone-200 grid grid-cols-2 gap-8 text-xs font-mono print:break-inside-avoid">
            <div>
              <span className="text-[10px] text-stone-500 uppercase block mb-1">
                Audited By:
              </span>
              <div className="border-b border-stone-400 pb-1 font-bold text-charcoal-900">
                Commercial Contracts & Governance Team
              </div>
              <span className="text-[10px] text-stone-400">
                Verified against Company Risk Thresholds & General Conditions
              </span>
            </div>

            <div>
              <span className="text-[10px] text-stone-500 uppercase block mb-1">
                Commercial Director / Chief Estimator Approval:
              </span>
              <div className="border-b border-stone-400 pb-5"></div>
              <div className="flex justify-between text-[10px] text-stone-400 mt-1">
                <span>Authorized Signatory</span>
                <span>Date: _______________</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
