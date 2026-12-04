"use client";

import React, { useState } from "react";
import {
  AuditFinding,
  WorkflowModule,
  CurrencyCode,
  ConstructionAuditResponse,
  UserRole,
} from "@/lib/types";
import { formatCurrencyValue, getCurrencySymbol, localizeCurrencyText } from "@/lib/constructionPresets";
import { getExposureBand, EXPOSURE_BAND_LABELS } from "./RiskMatrix3x3";
import {
  Check,
  CheckCircle2,
  XCircle,
  ShieldAlert,
  ShieldCheck,
  Shield,
  FileText,
  ChevronDown,
  ChevronUp,
  Clock,
  Lock,
  Upload,
  Search,
  Edit3,
  RotateCcw,
  X,
  Filter,
} from "lucide-react";
import { SafeRedlineView } from "./SafeRedlineView";

interface ClauseAuditFeedProps {
  auditData: ConstructionAuditResponse;
  module: WorkflowModule;
  currency: CurrencyCode | string;
  baselineScopeText?: string;
  baselineScopeTitle?: string;
  onToggleRedline: (findingId: string) => void;
  activeRole?: UserRole;
  onDirectorSignOff?: (findingId: string) => void;
  onEscalateToDirector?: (findingId: string) => void;
  onUploadClick?: () => void;
  onFileDrop?: (file: File) => void;
  isCleared?: boolean;
  onUpdateRedline?: (findingId: string, customRedline: string) => void;
  onResetRedline?: (findingId: string) => void;
  matrixFilter?: { severity: string; exposure: string } | null;
  onClearMatrixFilter?: () => void;
}

function formatHouseRule(rule?: string): string | null {
  if (!rule) return null;
  if (rule.includes("allow_pay_if_paid is False") || rule.toLowerCase().includes("allow_pay_if_paid")) {
    return "House Rule Breach: Contingent pay-if-paid clauses are prohibited";
  }
  if (rule.toLowerCase().includes("liquidated_damages") || rule.toLowerCase().includes("damages cap")) {
    return "House Rule Breach: Liquidated damages exceed allowable company cap (10%)";
  }
  if (rule.toLowerCase().includes("overhead") || rule.toLowerCase().includes("markup")) {
    return "House Rule Breach: Variation OH&P markup exceeds allowable ceiling (15%)";
  }
  if (rule.toLowerCase().includes("general_liability") || rule.toLowerCase().includes("gl limit")) {
    return "House Rule Breach: General liability coverage below required policy minimum";
  }
  if (rule.toLowerCase().includes("retention") || rule.toLowerCase().includes("retainage")) {
    return "House Rule Breach: Retainage rate violates standard policy";
  }
  if (rule.toLowerCase().includes("notice_window")) {
    return "House Rule Breach: Notice window shorter than required minimum";
  }
  return rule.replace(/Violates Company Playbook:\s*/i, "House Rule Breach: ");
}

export function ClauseAuditFeed({
  auditData,
  module,
  currency,
  baselineScopeText,
  baselineScopeTitle,
  onToggleRedline,
  activeRole = "commercial_director",
  onDirectorSignOff,
  onEscalateToDirector,
  onUploadClick,
  onFileDrop,
  isCleared = false,
  onUpdateRedline,
  onResetRedline,
  matrixFilter = null,
  onClearMatrixFilter,
}: ClauseAuditFeedProps) {
  const [showBaselineSOW, setShowBaselineSOW] = useState<boolean>(false);
  const [filterSeverity, setFilterSeverity] = useState<string>("ALL");
  const [selectedCategory, setSelectedCategory] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [expandedExcerpts, setExpandedExcerpts] = useState<Record<string, boolean>>({});
  const [editingRedlineId, setEditingRedlineId] = useState<string | null>(null);
  const [editedRedlineDraft, setEditedRedlineDraft] = useState<string>("");

  const toggleExcerpt = (findingId: string) => {
    setExpandedExcerpts((prev) => ({ ...prev, [findingId]: !prev[findingId] }));
  };

  const findings = auditData.findings || [];

  const categoryFilters = [
    { id: "ALL", label: "All Categories" },
    { id: "PAYMENT", label: "Payment & Retainage" },
    { id: "LIABILITY", label: "Indemnity & Liability" },
    { id: "DELAY", label: "Delay & LDs" },
    { id: "SCOPE", label: "Scope & Variations" },
    { id: "INSURANCE", label: "Insurance & Compliance" },
  ];

  const filteredFindings = findings.filter((f) => {
    // 0. 3x3 Exposure Grid cell filter (when active)
    if (matrixFilter && matrixFilter.severity && matrixFilter.exposure) {
      if (f.accepted || f.director_signed_off) return false;
      if (f.severity !== matrixFilter.severity) return false;
      if (getExposureBand(f.financial_exposure) !== matrixFilter.exposure) return false;
    }

    // 1. Severity filter
    if (filterSeverity !== "ALL" && f.severity !== filterSeverity) {
      return false;
    }

    // 2. Category filter
    if (selectedCategory !== "ALL") {
      const catUpper = (f.category || "").toUpperCase();
      const titleUpper = (f.issue_title || "").toUpperCase();
      if (selectedCategory === "PAYMENT") {
        if (
          !catUpper.includes("PAY") &&
          !catUpper.includes("RETENTION") &&
          !catUpper.includes("BILLING") &&
          !titleUpper.includes("PAY") &&
          !titleUpper.includes("RETAIN")
        )
          return false;
      } else if (selectedCategory === "LIABILITY") {
        if (
          !catUpper.includes("LIABIL") &&
          !catUpper.includes("INDEMN") &&
          !titleUpper.includes("LIABIL") &&
          !titleUpper.includes("INDEMN")
        )
          return false;
      } else if (selectedCategory === "DELAY") {
        if (
          !catUpper.includes("DELAY") &&
          !catUpper.includes("DAMAGES") &&
          !catUpper.includes("EOT") &&
          !catUpper.includes("TIME") &&
          !titleUpper.includes("DELAY") &&
          !titleUpper.includes("LIQUIDATED")
        )
          return false;
      } else if (selectedCategory === "SCOPE") {
        if (
          !catUpper.includes("SCOPE") &&
          !catUpper.includes("VARIATION") &&
          !catUpper.includes("MARKUP") &&
          !titleUpper.includes("SCOPE") &&
          !titleUpper.includes("VARIATION")
        )
          return false;
      } else if (selectedCategory === "INSURANCE") {
        if (
          !catUpper.includes("INSUR") &&
          !catUpper.includes("COI") &&
          !catUpper.includes("POLICY") &&
          !catUpper.includes("WAIVER") &&
          !titleUpper.includes("INSUR")
        )
          return false;
      }
    }

    // 3. Keyword / Clause search
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase().trim();
      const matchesId = f.finding_id.toLowerCase().includes(q);
      const matchesTitle = f.issue_title.toLowerCase().includes(q);
      const matchesClause = (f.clause_reference || "").toLowerCase().includes(q);
      const matchesExcerpt = (f.verbatim_excerpt || "").toLowerCase().includes(q);
      const matchesAction = (f.recommended_action || "").toLowerCase().includes(q);
      const matchesImpact = (f.commercial_impact || "").toLowerCase().includes(q);
      return (
        matchesId ||
        matchesTitle ||
        matchesClause ||
        matchesExcerpt ||
        matchesAction ||
        matchesImpact
      );
    }

    return true;
  });

  const acceptedCount = findings.filter((f) => f.accepted).length;
  const isClearedForSite = auditData.site_clearance_verdict === "Cleared for Site";
  const isDirector = activeRole === "commercial_director";
  const isQS = activeRole === "quantity_surveyor";
  const isSitePM = activeRole === "site_project_manager";

  return (
    <div className="space-y-2.5">
      {/* Module 3 (COI Compliance): Site Clearance Verdict Banner */}
      {module === "coi_compliance" && !isCleared && findings.length > 0 && (
        <div
          className={`p-3.5 rounded-lg border transition-all ${
            isClearedForSite
              ? "bg-sage-50/80 border-sage-300 text-sage-900"
              : "bg-crimson-50/80 border-crimson-300 text-crimson-900"
          }`}
        >
          <div className="flex items-start justify-between">
            <div className="flex items-center gap-3">
              <div
                className={`p-2 rounded-md ${
                  isClearedForSite ? "bg-sage-100 text-sage-700" : "bg-crimson-100 text-crimson-700"
                }`}
              >
                {isClearedForSite ? (
                  <ShieldCheck className="w-5 h-5" />
                ) : (
                  <ShieldAlert className="w-5 h-5" />
                )}
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-[10px] font-mono uppercase tracking-wider font-bold opacity-80">
                    Site Mobilization Clearance
                  </span>
                  <span
                    className={`text-[10px] font-mono px-2 py-0.5 rounded font-bold uppercase border ${
                      isClearedForSite
                        ? "bg-sage-200 border-sage-400 text-sage-900"
                        : "bg-crimson-200 border-crimson-400 text-crimson-900"
                    }`}
                  >
                    {auditData.site_clearance_verdict || "Hold Mobilization"}
                  </span>
                </div>
                <h3 className="text-sm font-bold text-charcoal-900 mt-0.5">
                  {isClearedForSite
                    ? "Subcontractor Cleared for Immediate Site Mobilization"
                    : "Hold Site Mobilization — Mandatory Policy Endorsements Deficient"}
                </h3>
              </div>
            </div>

            <div className="text-right pl-3 border-l border-stone-200">
              <span className="text-[9px] font-mono text-stone-500 uppercase block">Compliance Rating</span>
              <span className={`text-xl font-bold font-mono ${isClearedForSite ? "text-sage-700" : "text-crimson-700"}`}>
                {auditData.overall_risk_score}/100
              </span>
            </div>
          </div>

          {/* Quick Endorsement Checklist */}
          {auditData.workflow_metrics && (
            <div className="mt-2.5 pt-2.5 border-t border-stone-200/60 grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
              <div className="flex items-center gap-1.5 font-mono text-[11px]">
                {auditData.workflow_metrics.general_liability_limit_met ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-sage-600" />
                ) : (
                  <XCircle className="w-3.5 h-3.5 text-crimson-600" />
                )}
                <span>GL {getCurrencySymbol(currency)}2M Min Limit</span>
              </div>
              <div className="flex items-center gap-1.5 font-mono text-[11px]">
                {auditData.workflow_metrics.workers_comp_active ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-sage-600" />
                ) : (
                  <XCircle className="w-3.5 h-3.5 text-crimson-600" />
                )}
                <span>Workers&apos; Comp</span>
              </div>
              <div className="flex items-center gap-1.5 font-mono text-[11px]">
                {auditData.workflow_metrics.additional_insured_present ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-sage-600" />
                ) : (
                  <XCircle className="w-3.5 h-3.5 text-crimson-600" />
                )}
                <span>Additional Insured</span>
              </div>
              <div className="flex items-center gap-1.5 font-mono text-[11px]">
                {auditData.workflow_metrics.waiver_of_subrogation_present ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-sage-600" />
                ) : (
                  <XCircle className="w-3.5 h-3.5 text-crimson-600" />
                )}
                <span>Waiver of Subrogation</span>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Module 2 (Change Orders): Baseline SOW Reference Bar */}
      {module === "change_order" && (
        <div className="bg-white border border-stone-200 rounded-lg p-2.5 shadow-sm">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="p-1.5 bg-stone-100 text-charcoal-700 rounded border border-stone-200">
                <FileText className="w-3.5 h-3.5" />
              </div>
              <div>
                <span className="text-[10px] font-mono uppercase text-stone-500 font-semibold block">
                  Reference Baseline
                </span>
                <span className="text-xs font-semibold text-charcoal-900">
                  {baselineScopeTitle || "Executed Baseline Scope of Work (Base SOW)"}
                </span>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setShowBaselineSOW(!showBaselineSOW)}
              className="text-xs font-medium text-charcoal-800 hover:text-charcoal-900 flex items-center gap-1 px-2.5 py-1 rounded bg-stone-50 border border-stone-200 hover:bg-stone-100 transition-colors"
            >
              <span>{showBaselineSOW ? "Hide SOW" : "View SOW"}</span>
              {showBaselineSOW ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          </div>

          {showBaselineSOW && (
            <div className="mt-2 pt-2 border-t border-stone-100 text-xs text-charcoal-700 font-mono bg-alabaster p-2.5 rounded border border-stone-200 whitespace-pre-line leading-relaxed max-h-40 overflow-y-auto">
              {baselineScopeText ||
                "SECTION 15.3 — MECHANICAL SCOPE OF WORK BASELINE:\n- Trade Contractor base contract includes complete supply, rigging, hoist placement, and hookup of 2x 450-ton chillers.\n- Overtime premium requires advance written approval.\n- OH&P on approved additive variations strictly capped at 10% overhead + 5% profit.\n- Time extensions require contemporaneous CPM schedule fragment."}
            </div>
          )}
        </div>
      )}

      {/* Feed Search & Filter Control Center */}
      <div className="bg-white p-3 rounded-lg border border-stone-200 shadow-sm space-y-2.5">
        {/* Row 1: Search Bar & Severity Toggles */}
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-2">
          {/* Real-time Keyword & Clause Search */}
          <div className="relative flex-1">
            <Search className="w-3.5 h-3.5 text-stone-400 absolute left-2.5 top-2.5" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search clause # (e.g. 14.7), keyword, or risk title..."
              className="w-full pl-8 pr-7 py-1.5 text-xs font-sans rounded-md border border-stone-200 bg-stone-50/70 focus:bg-white focus:outline-none focus:ring-1 focus:ring-[#1E2022]"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="absolute right-2 top-2 text-stone-400 hover:text-stone-700 text-xs"
                title="Clear search"
              >
                ✕
              </button>
            )}
          </div>

          {/* Severity Buttons */}
          <div className="flex items-center gap-1 text-xs font-mono shrink-0">
            <span className="text-stone-400 text-[10px] uppercase mr-0.5 hidden xs:inline">Severity:</span>
            {(["ALL", "CRITICAL", "HIGH", "MODERATE"] as const).map((sev) => (
              <button
                key={sev}
                type="button"
                onClick={() => setFilterSeverity(sev)}
                className={`px-2 py-1 rounded text-[10px] transition-all border ${
                  filterSeverity === sev
                    ? "bg-[#1E2022] text-[#F7F5F2] border-[#1E2022] font-bold"
                    : "bg-white text-stone-600 border-stone-200 hover:bg-stone-50"
                }`}
              >
                {sev}
              </button>
            ))}
          </div>
        </div>

        {/* Row 2: Category Filter Chips & Counter */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-1.5 border-t border-stone-100 text-xs font-mono">
          <div className="flex items-center gap-1.5 overflow-x-auto scrollbar-none py-0.5 max-w-full">
            <Filter className="w-3 h-3 text-stone-400 shrink-0" />
            {categoryFilters.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => setSelectedCategory(cat.id)}
                className={`px-2 py-0.5 rounded text-[10.5px] font-medium whitespace-nowrap transition-all border ${
                  selectedCategory === cat.id
                    ? "bg-[#FCF6E3] text-[#8C6510] border-[#E5C87A] font-bold shadow-2xs"
                    : "bg-stone-50 text-stone-600 border-stone-200 hover:bg-stone-100"
                }`}
              >
                {cat.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2 shrink-0 text-[10.5px] text-stone-500">
            {matrixFilter && matrixFilter.severity && matrixFilter.exposure && (
              <button
                type="button"
                onClick={() => onClearMatrixFilter && onClearMatrixFilter()}
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#1E2022] text-[#F7F5F2] text-[10px] font-mono font-semibold hover:bg-[#2A2D30] transition-colors"
                title="Clear Exposure Grid filter"
              >
                <span>
                  Grid: {matrixFilter.severity} ({EXPOSURE_BAND_LABELS[matrixFilter.exposure] || matrixFilter.exposure})
                </span>
                <X className="w-2.5 h-2.5 text-[#DFB13B]" />
              </button>
            )}
            <span>
              {filteredFindings.length} of {findings.length} provision{findings.length === 1 ? "" : "s"}
            </span>
            {(filterSeverity !== "ALL" || selectedCategory !== "ALL" || searchQuery || Boolean(matrixFilter?.severity)) && (
              <button
                type="button"
                onClick={() => {
                  setFilterSeverity("ALL");
                  setSelectedCategory("ALL");
                  setSearchQuery("");
                  if (onClearMatrixFilter) onClearMatrixFilter();
                }}
                className="text-amber-800 hover:text-amber-950 font-semibold underline"
              >
                Reset
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Compact Clause Cards List */}
      <div className="space-y-2">
        {findings.length === 0 || isCleared ? (
          <div
            onClick={() => onUploadClick && onUploadClick()}
            onDragOver={(e) => {
              e.preventDefault();
              e.stopPropagation();
            }}
            onDrop={(e) => {
              e.preventDefault();
              e.stopPropagation();
              const droppedFile = e.dataTransfer?.files?.[0];
              if (droppedFile && onFileDrop) {
                onFileDrop(droppedFile);
              }
            }}
            className="bg-white border-2 border-dashed border-[#DFB13B]/60 hover:border-[#DFB13B] rounded-xl p-8 text-center transition-all cursor-pointer group bg-[#FCF6E3]/20 hover:bg-[#FCF6E3]/40 shadow-xs"
          >
            <div className="w-12 h-12 rounded-full bg-[#FCF6E3] border border-[#E5C87A] flex items-center justify-center mx-auto mb-3 text-[#C69320] group-hover:scale-105 transition-transform">
              <Upload className="w-6 h-6 text-[#C69320]" />
            </div>
            <h3 className="text-sm font-bold text-[#1E2022] font-mono uppercase tracking-wide">
              Document Audit Queue Cleared
            </h3>
            <p className="text-xs text-stone-500 max-w-md mx-auto mt-1 leading-relaxed">
              Drop PDF, DOCX, or TXT contract file here, or pick a Standard Contract Template above
            </p>
            <div className="mt-4 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#1E2022] text-[#F7F5F2] hover:bg-[#2A2D30] hover:border-[#DFB13B] border border-[#1E2022] text-xs font-mono font-semibold shadow-sm transition-all">
              <Upload className="w-3.5 h-3.5 text-[#DFB13B]" />
              <span>Select Document to Scan (.pdf, .docx, .txt)</span>
            </div>
          </div>
        ) : filteredFindings.length === 0 ? (
          <div className="bg-white border border-stone-200 rounded-lg p-6 text-center text-stone-500 shadow-sm space-y-2">
            <CheckCircle2 className="w-6 h-6 mx-auto text-stone-400 mb-1" />
            <p className="text-xs font-semibold text-charcoal-800">
              No provisions match the current search & category filter.
            </p>
            <button
              type="button"
              onClick={() => {
                setFilterSeverity("ALL");
                setSelectedCategory("ALL");
                setSearchQuery("");
                if (onClearMatrixFilter) onClearMatrixFilter();
              }}
              className="text-xs font-mono text-amber-800 hover:text-amber-950 underline font-bold"
            >
              Reset all filters
            </button>
          </div>
        ) : (
          filteredFindings.map((finding) => {
            const isCritical = finding.severity === "CRITICAL";
            const isHigh = finding.severity === "HIGH";
            const isAccepted = !!finding.accepted;
            // Only CRITICAL and HIGH (or explicit requires_director_sign_off) require Director sign-off
            const isGated =
              isCritical ||
              isHigh ||
              !!finding.requires_director_sign_off;
            const isDirectorSignedOff = !!finding.director_signed_off;
            const isEscalated = !!finding.escalated_at;

            const houseRule = formatHouseRule(finding.policy_or_threshold_breached);

            return (
              <div
                key={finding.finding_id}
                className={`bg-white border rounded-lg shadow-sm transition-all overflow-hidden ${
                  isAccepted || isDirectorSignedOff
                    ? "border-sage-400 ring-1 ring-sage-200 bg-sage-50/20"
                    : isCritical
                    ? "border-crimson-200/90 hover:border-crimson-300"
                    : isHigh
                    ? "border-amber-200/90 hover:border-amber-300"
                    : "border-stone-200 hover:border-stone-300"
                }`}
              >
                {/* 1. Single-Line Header Row with Governance Badges */}
                <div className="px-3 py-2 flex items-center justify-between gap-2 border-b border-stone-100 bg-stone-50/50">
                  <div className="flex items-center gap-2 min-w-0 flex-1">
                    <span className="text-[10px] font-mono font-bold text-stone-600 bg-white px-1.5 py-0.5 rounded border border-stone-200 shrink-0">
                      {finding.finding_id}
                    </span>
                    <span
                      className={`text-[9.5px] font-mono font-bold px-1.5 py-0.5 rounded uppercase border shrink-0 ${
                        isCritical
                          ? "bg-crimson-50 text-crimson-800 border-crimson-200"
                          : isHigh
                          ? "bg-amber-50 text-amber-800 border-amber-200"
                          : "bg-stone-100 text-stone-700 border-stone-200"
                      }`}
                    >
                      {finding.severity}
                    </span>

                    {/* Maker-Checker Sign-off Gate Pill */}
                    {isGated && (
                      <span
                        className={`text-[9px] font-mono font-semibold px-1.5 py-0.5 rounded border flex items-center gap-1 shrink-0 ${
                          isDirectorSignedOff
                            ? "bg-[#FCF6E3] text-[#8C6510] border-[#C69320]"
                            : isEscalated
                            ? "bg-[#FEF7EC] text-[#D9822B] border-[#E5C87A]"
                            : "bg-[#FEF7EC] text-[#D9822B] border-[#E5C87A]"
                        }`}
                      >
                        {isDirectorSignedOff ? (
                          <>
                            <ShieldCheck className="w-3 h-3 text-[#C69320]" />
                            <span>Director Authorized</span>
                          </>
                        ) : isEscalated ? (
                          <>
                            <Clock className="w-3 h-3 text-[#D9822B]" />
                            <span>Escalated to Director</span>
                          </>
                        ) : (
                          <>
                            <ShieldAlert className="w-3 h-3 text-[#D9822B]" />
                            <span>Requires Director Sign-Off</span>
                          </>
                        )}
                      </span>
                    )}

                    <h4 className="text-xs font-bold text-charcoal-900 truncate">
                      {localizeCurrencyText(finding.issue_title, auditData.currency, currency)}
                    </h4>
                  </div>

                  {/* Financial Exposure Badge */}
                  {finding.financial_exposure && finding.financial_exposure > 0 && (
                    <div className="shrink-0 text-right">
                      <span
                        className={`text-xs font-mono font-bold ${
                          isAccepted || isDirectorSignedOff
                            ? "text-stone-400 line-through"
                            : isCritical
                            ? "text-crimson-800"
                            : "text-amber-800"
                        }`}
                      >
                        +{formatCurrencyValue(finding.financial_exposure, currency)}
                      </span>
                    </div>
                  )}
                </div>

                {/* 2. Verbatim Excerpt or Omission Indicator */}
                {finding.verbatim_excerpt ? (
                  (() => {
                    const isExcerptExpanded = !!expandedExcerpts[finding.finding_id];
                    return (
                      <div className="bg-stone-50/70 border-b border-stone-200/80 text-[11px] font-mono text-charcoal-800 leading-snug">
                        {/* Excerpt Header Row with Badges and Expand Toggle */}
                        <div className="px-3 py-1.5 flex items-center justify-between gap-2 border-b border-stone-100/70">
                          <div className="flex items-center gap-1.5 min-w-0">
                            <span className="text-stone-400 font-sans font-semibold text-[9.5px] uppercase tracking-wider">
                              Source Evidence:
                            </span>
                            {finding.clause_reference && (
                              <span className="bg-white border border-stone-200 px-1.5 py-0.5 rounded font-semibold text-charcoal-800 text-[10px]">
                                {finding.clause_reference}
                              </span>
                            )}
                            {finding.page_number && (
                              <span className="bg-stone-100 border border-stone-200 px-1.5 py-0.5 rounded font-semibold text-[10px] text-stone-600">
                                p. {finding.page_number}
                              </span>
                            )}
                            <span className="text-sage-700 font-semibold bg-sage-50 border border-sage-200 px-1.5 py-0.5 rounded text-[9px] uppercase tracking-wider">
                              Verified
                            </span>
                          </div>

                          <button
                            type="button"
                            onClick={() => toggleExcerpt(finding.finding_id)}
                            className="text-[10px] font-mono text-stone-600 hover:text-charcoal-900 flex items-center gap-1 font-semibold px-1.5 py-0.5 rounded hover:bg-stone-200/60 transition-colors shrink-0"
                            title={isExcerptExpanded ? "Collapse verbatim excerpt" : "Expand full verbatim excerpt"}
                          >
                            <span>{isExcerptExpanded ? "Collapse" : "Expand Excerpt"}</span>
                            {isExcerptExpanded ? (
                              <ChevronUp className="w-3 h-3 text-stone-500" />
                            ) : (
                              <ChevronDown className="w-3 h-3 text-stone-500" />
                            )}
                          </button>
                        </div>

                        {/* Excerpt Body: Truncated Preview or Full Formatted Quote */}
                        <div className="px-3 py-2">
                          {isExcerptExpanded ? (
                            <div className="bg-[#FCFBF9] border-l-2 border-[#C69320] p-2.5 rounded-r text-xs font-mono text-charcoal-900 whitespace-pre-wrap leading-relaxed shadow-xs">
                              <span className="font-semibold text-stone-400 mr-1 select-none text-sm font-serif">“</span>
                              <span className="font-medium">{finding.verbatim_excerpt}</span>
                              <span className="font-semibold text-stone-400 ml-1 select-none text-sm font-serif">”</span>
                            </div>
                          ) : (
                            <div
                              onClick={() => toggleExcerpt(finding.finding_id)}
                              className="cursor-pointer hover:text-charcoal-900 group flex items-center gap-1.5"
                              title="Click to view full verbatim clause"
                            >
                              <span className="italic font-medium truncate flex-1 text-charcoal-800 group-hover:text-charcoal-900">
                                &ldquo;{finding.verbatim_excerpt}&rdquo;
                              </span>
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })()
                ) : finding.is_omission || finding.evidence_status === "POTENTIAL_OMISSION" ? (
                  <div className="px-3 py-1.5 bg-amber-50/50 border-b border-amber-100/70 text-[11px] font-mono text-amber-900 leading-snug flex items-center justify-between gap-2">
                    <div className="truncate flex-1 flex items-center gap-1.5">
                      <span className="text-[9.5px] font-bold uppercase px-1.5 py-0.2 rounded bg-amber-100 text-amber-800 border border-amber-200">
                        Omission
                      </span>
                      <span className="text-stone-600 font-sans text-xs">
                        No supporting clause found in submitted agreement.
                      </span>
                    </div>
                    <span className="text-amber-700 font-semibold text-[9.5px] uppercase font-mono">
                      Contract Gap
                    </span>
                  </div>
                ) : null}

                {/* 3. Card Body */}
                <div className="p-3 space-y-2">
                  {/* Combined 1-Line Commercial Impact & House Rule Note */}
                  <div className="text-xs leading-relaxed text-charcoal-700 bg-stone-50/80 border border-stone-200/70 rounded p-2 flex flex-wrap items-center justify-between gap-1.5">
                    <div className="flex-1 min-w-[240px]">
                      <strong className="text-charcoal-900 font-semibold mr-1">
                        Commercial Risk:
                      </strong>
                      <span>
                        {localizeCurrencyText(
                          finding.commercial_impact || finding.commercial_risk_analysis,
                          auditData.currency,
                          currency
                        )}
                      </span>
                    </div>

                    {houseRule && (
                      <span className="text-[10px] font-mono font-semibold text-crimson-800 bg-crimson-50 px-2 py-0.5 rounded border border-crimson-200 shrink-0">
                        {houseRule}
                      </span>
                    )}
                  </div>

                  {/* True Inline Visual Redline & Inline Amendment Customization */}
                  {editingRedlineId === finding.finding_id ? (
                    <div className="bg-[#FCFBF9] border border-[#DFB13B] rounded-lg p-3 space-y-2 text-xs font-mono shadow-xs">
                      <div className="flex items-center justify-between">
                        <span className="text-[10px] uppercase font-bold text-[#8C6510] flex items-center gap-1.5">
                          <Edit3 className="w-3.5 h-3.5 text-[#C69320]" />
                          <span>Customize Amendment Wording</span>
                        </span>
                        {finding.original_suggested_redline && onResetRedline && (
                          <button
                            type="button"
                            onClick={() => {
                              onResetRedline(finding.finding_id);
                              setEditedRedlineDraft(finding.original_suggested_redline || "");
                            }}
                            className="text-[10px] text-amber-800 hover:text-amber-950 underline flex items-center gap-1 font-semibold"
                            title="Reset to initial AI suggestion"
                          >
                            <RotateCcw className="w-3 h-3 text-amber-700" />
                            <span>Reset to AI Default</span>
                          </button>
                        )}
                      </div>
                      <textarea
                        value={editedRedlineDraft}
                        onChange={(e) => setEditedRedlineDraft(e.target.value)}
                        rows={3}
                        placeholder="Enter customized clause wording (e.g. STRIKE: '...' INSERT: '...' or plain contract text)..."
                        className="w-full p-2 text-xs font-mono bg-white border border-stone-300 rounded focus:ring-1 focus:ring-[#1E2022] focus:outline-none"
                      />
                      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 pt-1">
                        <span className="text-[10px] text-stone-500 font-sans">
                          Customized phrasing automatically syncs into Commercial Rider transmittal upon approval.
                        </span>
                        <div className="flex items-center gap-2 self-end sm:self-auto">
                          <button
                            type="button"
                            onClick={() => setEditingRedlineId(null)}
                            className="px-2.5 py-1 rounded border border-stone-300 bg-white hover:bg-stone-100 text-stone-700 text-[11px] font-semibold"
                          >
                            Cancel
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              if (onUpdateRedline) {
                                onUpdateRedline(finding.finding_id, editedRedlineDraft);
                              }
                              setEditingRedlineId(null);
                            }}
                            className="px-3 py-1 rounded bg-[#1E2022] hover:bg-[#2A2D30] text-[#F7F5F2] text-[11px] font-bold flex items-center gap-1"
                          >
                            <Check className="w-3 h-3 text-[#DFB13B]" />
                            <span>Save Amendment</span>
                          </button>
                        </div>
                      </div>
                    </div>
                  ) : (
                    finding.suggested_redline && (
                      <div className="bg-white border border-stone-200 rounded p-2.5 text-xs text-charcoal-800 leading-relaxed font-sans space-y-1.5">
                        <div className="flex items-center justify-between text-[9.5px] font-mono uppercase font-bold text-stone-500">
                          <div className="flex items-center gap-2">
                            <span>Proposed Contract Amendment:</span>
                            {finding.original_suggested_redline && (
                              <span className="text-[9px] px-1.5 py-0.2 rounded bg-amber-100 text-amber-900 border border-amber-300 font-bold">
                                Custom Wording
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-2">
                            {finding.original_suggested_redline && onResetRedline && (
                              <button
                                type="button"
                                onClick={() => onResetRedline(finding.finding_id)}
                                className="text-stone-500 hover:text-charcoal-900 flex items-center gap-1 font-semibold text-[10px] underline"
                                title="Reset to initial AI suggestion"
                              >
                                <RotateCcw className="w-2.5 h-2.5 text-stone-400" />
                                <span>Reset Default</span>
                              </button>
                            )}
                            {!isSitePM && onUpdateRedline && (
                              <button
                                type="button"
                                onClick={() => {
                                  setEditingRedlineId(finding.finding_id);
                                  setEditedRedlineDraft(finding.suggested_redline || "");
                                }}
                                className="text-[#8C6510] hover:text-[#5E4207] flex items-center gap-1 font-bold text-[10px] hover:bg-[#FCF6E3] px-1.5 py-0.5 rounded transition-colors"
                                title="Edit proposed amendment wording"
                              >
                                <Edit3 className="w-3 h-3 text-[#C69320]" />
                                <span>Customize</span>
                              </button>
                            )}
                          </div>
                        </div>
                        <SafeRedlineView
                          redlineText={localizeCurrencyText(
                            finding.suggested_redline,
                            auditData.currency,
                            currency
                          )}
                        />
                      </div>
                    )
                  )}

                  {/* Footer Row: Action & Maker-Checker Approval Gate */}
                  <div className="pt-1 flex items-center justify-between gap-2">
                    <span className="text-[10.5px] text-stone-500 truncate">
                      {localizeCurrencyText(finding.recommended_action, auditData.currency, currency)}
                    </span>

                    {/* Role-Based Maker-Checker Action Logic */}
                    {isGated ? (
                      isDirectorSignedOff ? (
                        <button
                          type="button"
                          onClick={() =>
                            onDirectorSignOff
                              ? onDirectorSignOff(finding.finding_id)
                              : onToggleRedline(finding.finding_id)
                          }
                          className="px-3 py-1 rounded text-xs font-mono font-bold flex items-center gap-1.5 bg-[#2E7D5B] text-white hover:bg-[#25684b] shadow-sm shrink-0"
                        >
                          <Check className="w-3.5 h-3.5" />
                          <span>Director Authorized ✓</span>
                        </button>
                      ) : isDirector ? (
                        <button
                          type="button"
                          onClick={() =>
                            onDirectorSignOff
                              ? onDirectorSignOff(finding.finding_id)
                              : onToggleRedline(finding.finding_id)
                          }
                          className="px-3.5 py-1.5 rounded text-xs font-mono font-bold flex items-center gap-1.5 bg-[#1E2022] text-[#F7F5F2] hover:bg-[#2A2D30] hover:border-[#DFB13B] shadow-sm border border-[#1E2022] shrink-0 transition-all"
                        >
                          <Shield className="w-3.5 h-3.5 text-[#DFB13B]" />
                          <span>Authorize & Sign Off</span>
                        </button>
                      ) : isQS ? (
                        <button
                          type="button"
                          onClick={() =>
                            onEscalateToDirector && onEscalateToDirector(finding.finding_id)
                          }
                          className={`px-3 py-1 rounded text-xs font-mono font-bold flex items-center gap-1.5 border shadow-sm shrink-0 transition-all ${
                            isEscalated
                              ? "bg-amber-100 text-amber-900 border-amber-300"
                              : "bg-amber-50 text-amber-900 border-amber-300 hover:bg-amber-100"
                          }`}
                        >
                          <Clock className="w-3.5 h-3.5 text-amber-700" />
                          <span>
                            {isEscalated ? "Escalated to Director" : "Escalate for Director Sign-Off"}
                          </span>
                        </button>
                      ) : (
                        <span className="text-[10.5px] font-mono text-stone-500 bg-stone-100 px-2.5 py-1 rounded border border-stone-200 flex items-center gap-1 shrink-0">
                          <Lock className="w-3 h-3 text-stone-400" />
                          <span>Director Sign-Off Required</span>
                        </span>
                      )
                    ) : (
                      // Ungated (Moderate/Low) Items
                      isSitePM ? (
                        <span className="text-[10.5px] font-mono text-stone-500 bg-stone-100 px-2 py-1 rounded border border-stone-200 flex items-center gap-1 shrink-0">
                          <Lock className="w-3 h-3 text-stone-400" />
                          <span>Director / QS Clearance Required</span>
                        </span>
                      ) : (
                        <button
                          type="button"
                          onClick={() => onToggleRedline(finding.finding_id)}
                          className={`px-3 py-1 rounded text-xs font-mono font-bold flex items-center gap-1.5 transition-all shrink-0 ${
                            isAccepted
                              ? "bg-[#2E7D5B] text-white hover:bg-[#25684b] shadow-sm"
                              : "bg-[#1E2022] text-[#F7F5F2] hover:bg-[#2A2D30] hover:border-[#DFB13B] shadow-sm border border-[#1E2022]"
                          }`}
                        >
                          <Check className={`w-3.5 h-3.5 ${isAccepted ? "text-white" : "text-[#DFB13B]"}`} />
                          <span>{isAccepted ? "Amendment Approved ✓" : "Approve Amendment"}</span>
                        </button>
                      )
                    )}
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
