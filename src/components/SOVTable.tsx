"use client";

import React, { useState, useEffect } from "react";
import { PayAppAuditResult, SOVLineItem, UserRole } from "@/lib/types";
import { formatCurrencyValue, localizeCurrencyText } from "@/lib/constructionPresets";
import {
  AlertTriangle,
  CheckCircle2,
  FileCheck,
  FileWarning,
  Database,
  Upload,
} from "lucide-react";

interface SOVTableProps {
  payAppData: PayAppAuditResult;
  currency?: string;
  onWithholdItem?: (itemNumber: string) => void;
  withheldItems?: string[];
  onUploadClick?: () => void;
  onFileDrop?: (file: File) => void;
  isCleared?: boolean;
  activeRole?: UserRole;
}

export function SOVTable({
  payAppData,
  currency,
  onWithholdItem,
  withheldItems = [],
  onUploadClick,
  onFileDrop,
  isCleared = false,
  activeRole = "commercial_director",
}: SOVTableProps) {
  const [filterOverbilledOnly, setFilterOverbilledOnly] = useState<boolean>(false);

  useEffect(() => {
    setFilterOverbilledOnly(false);
  }, [payAppData.audit_id, isCleared]);

  const activeCurrency = currency || payAppData.currency || "USD";
  const lines = payAppData.line_item_variances || [];
  const filteredLines = lines.filter((line) => {
    if (filterOverbilledOnly) {
      return (
        line.variance_status === "CRITICAL_OVERBILLING" ||
        (line.overbilled_amount && line.overbilled_amount > 0)
      );
    }
    return true;
  });

  const hasLienWaiver = !payAppData.missing_lien_waiver;
  const isOverbilled = payAppData.overbilling_detected;
  const isDirector = activeRole === "commercial_director";
  const isTableCleared = isCleared || lines.length === 0 || payAppData.total_scheduled_value === 0;

  if (isTableCleared) {
    return (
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
          Pay Application Audit Queue Cleared
        </h3>
        <p className="text-xs text-stone-500 max-w-md mx-auto mt-1 leading-relaxed">
          Drop CSV or TXT Schedule of Values file here, or pick a Standard Contract Template above
        </p>
        <div className="mt-4 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#1E2022] text-[#F7F5F2] hover:bg-[#2A2D30] hover:border-[#DFB13B] border border-[#1E2022] text-xs font-mono font-semibold shadow-sm transition-all">
          <Upload className="w-3.5 h-3.5 text-[#DFB13B]" />
          <span>Select SOV Schedule File</span>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-3.5">
      {/* Executive SOV Metrics Strip */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
        <div className="bg-white p-3 rounded-lg border border-stone-200 shadow-sm">
          <span className="text-[10px] font-mono uppercase text-stone-500 font-semibold block">
            Scheduled Contract Sum
          </span>
          <div className="text-lg font-bold font-mono text-charcoal-900 mt-1 tabular-nums">
            {formatCurrencyValue(payAppData.total_scheduled_value, activeCurrency)}
          </div>
          <span className="text-[10px] text-stone-500 font-mono">
            {lines.length} SOV Line Items
          </span>
        </div>

        <div className="bg-white p-3 rounded-lg border border-stone-200 shadow-sm">
          <span className="text-[10px] font-mono uppercase text-stone-500 font-semibold block">
            Current Draw Requested
          </span>
          <div className="text-lg font-bold font-mono text-charcoal-900 mt-1 tabular-nums">
            {formatCurrencyValue(payAppData.total_current_billed, activeCurrency)}
          </div>
          <span className="text-[10px] text-stone-500 font-mono">
            Period Ending: {payAppData.period_ending}
          </span>
        </div>

        <div className="bg-white p-3 rounded-lg border border-stone-200 shadow-sm">
          <span className="text-[10px] font-mono uppercase text-stone-500 font-semibold block">
            Retainage (10%) Withheld
          </span>
          <div className="text-lg font-bold font-mono text-amber-700 mt-1 tabular-nums">
            {formatCurrencyValue(payAppData.current_retention_withheld, activeCurrency)}
          </div>
          <span className="text-[10px] text-stone-500 font-mono">
            Cumulative: {formatCurrencyValue(payAppData.total_retention_withheld, activeCurrency)}
          </span>
        </div>

        <div className="bg-white p-3 rounded-lg border border-stone-200 shadow-sm">
          <span className="text-[10px] font-mono uppercase text-stone-500 font-semibold block">
            Recommended Net Payment
          </span>
          <div className="text-lg font-bold font-mono text-sage-700 mt-1 tabular-nums">
            {formatCurrencyValue(payAppData.net_payment_recommended, activeCurrency)}
          </div>
          <span className="text-[10px] font-mono text-stone-500 truncate block">
            {payAppData.compliance_status === "APPROVED_FOR_PAYMENT"
              ? "Status: Approved for Payment"
              : payAppData.compliance_status === "APPROVED_AS_NOTED_WITHHOLDINGS"
              ? "Status: Approved with Withholdings"
              : "Status: Adjustments Required"}
          </span>
        </div>
      </div>

      {/* Overbilling & Lien Waiver Alert Banners */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
        {/* Overbilling Banner */}
        <div
          className={`p-3 rounded-lg border flex items-start gap-2.5 shadow-sm ${
            isOverbilled
              ? "bg-crimson-50/80 border-crimson-300 text-crimson-900"
              : "bg-sage-50/80 border-sage-300 text-sage-900"
          }`}
        >
          <div
            className={`p-1.5 rounded-md shrink-0 ${
              isOverbilled ? "bg-crimson-100 text-crimson-700" : "bg-sage-100 text-sage-700"
            }`}
          >
            {isOverbilled ? (
              <AlertTriangle className="w-4 h-4" />
            ) : (
              <CheckCircle2 className="w-4 h-4" />
            )}
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="text-[10px] font-mono uppercase font-bold tracking-wider">
                SOV Variance Audit
              </span>
              <span
                className={`text-[9.5px] font-mono font-bold px-1.5 py-0.2 rounded uppercase border ${
                  isOverbilled
                    ? "bg-crimson-200 border-crimson-400 text-crimson-900"
                    : "bg-sage-200 border-sage-400 text-sage-900"
                }`}
              >
                {isOverbilled ? "Overbilling Detected" : "SOV Quantities Compliant"}
              </span>
            </div>
            <p className="text-xs font-semibold text-charcoal-900 mt-0.5 truncate">
              {isOverbilled
                ? `Critical Variance: ${formatCurrencyValue(payAppData.overbilled_amount || 0, activeCurrency)} billed beyond cap.`
                : "All line items within scheduled values and completed milestone caps."}
            </p>
          </div>
        </div>

        {/* Lien Waiver Banner */}
        <div
          className={`p-3 rounded-lg border flex items-start gap-2.5 shadow-sm ${
            hasLienWaiver
              ? "bg-sage-50/80 border-sage-300 text-sage-900"
              : "bg-amber-50/80 border-amber-300 text-amber-900"
          }`}
        >
          <div
            className={`p-1.5 rounded-md shrink-0 ${
              hasLienWaiver ? "bg-sage-100 text-sage-700" : "bg-amber-100 text-amber-700"
            }`}
          >
            {hasLienWaiver ? (
              <FileCheck className="w-4 h-4" />
            ) : (
              <FileWarning className="w-4 h-4" />
            )}
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="text-[10px] font-mono uppercase font-bold tracking-wider">
                Statutory Security
              </span>
              <span
                className={`text-[9.5px] font-mono font-bold px-1.5 py-0.2 rounded uppercase border ${
                  hasLienWaiver
                    ? "bg-sage-200 border-sage-400 text-sage-900"
                    : "bg-amber-200 border-amber-400 text-amber-900"
                }`}
              >
                {hasLienWaiver ? "Conditional Lien Waiver on File" : "Lien Waiver Missing"}
              </span>
            </div>
            <p className="text-xs font-semibold text-charcoal-900 mt-0.5 truncate">
              {hasLienWaiver
                ? "Interim conditional lien release executed through payment application date."
                : "Hold check release until executed statutory lien waiver is delivered."}
            </p>
          </div>
        </div>
      </div>

      {/* Schedule of Values Table Header & Actions */}
      <div className="bg-white border border-stone-200 rounded-lg shadow-sm overflow-hidden">
        <div className="p-3 bg-stone-50/60 border-b border-stone-200 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Database className="w-4 h-4 text-charcoal-700" />
            <h4 className="text-xs font-bold font-mono uppercase tracking-wider text-charcoal-900">
              AIA G702 / G703 Schedule of Values Variance Table
            </h4>
            <span className="text-[9.5px] font-mono text-stone-500 bg-stone-100 px-1.5 py-0.5 rounded border border-stone-200">
              Draw #{String(payAppData.application_number).padStart(2, "0")}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setFilterOverbilledOnly(!filterOverbilledOnly)}
              className={`text-xs font-mono px-2 py-0.5 rounded border transition-all ${
                filterOverbilledOnly
                  ? "bg-crimson-600 text-white border-crimson-700 font-semibold"
                  : "bg-white text-stone-600 border-stone-200 hover:bg-stone-50"
              }`}
            >
              {filterOverbilledOnly ? "Showing Overbilled Only" : "Filter Overbilled"}
            </button>
          </div>
        </div>

        {/* Table: Compacted padding px-2.5 py-2, concise headers, fitting 1280px screen */}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono border-collapse">
            <thead>
              <tr className="bg-stone-100/70 border-b border-stone-200 text-stone-600 text-[10px] uppercase">
                <th className="py-2 px-2.5 font-semibold w-[45px]">Item</th>
                <th className="py-2 px-2.5 font-semibold min-w-[120px] max-w-[150px]">Description</th>
                <th className="py-2 px-2.5 font-semibold text-right whitespace-nowrap">Scheduled</th>
                <th className="py-2 px-2.5 font-semibold text-right whitespace-nowrap">Prev Billed</th>
                <th className="py-2 px-2.5 font-semibold text-right whitespace-nowrap">Current Draw</th>
                <th className="py-2 px-2.5 font-semibold text-right whitespace-nowrap">Total Billed</th>
                <th className="py-2 px-2.5 font-semibold text-center whitespace-nowrap">% Done</th>
                <th className="py-2 px-2.5 font-semibold text-center whitespace-nowrap">Status / Variance</th>
                <th className="py-2 px-2.5 font-semibold text-right whitespace-nowrap">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100 text-charcoal-800">
              {filteredLines.map((line) => {
                const totalBilled =
                  line.total_billed_to_date ||
                  line.previous_billed + line.current_billed;
                const pct =
                  line.billed_pct ||
                  (line.scheduled_value > 0
                    ? Math.round((totalBilled / line.scheduled_value) * 1000) / 10
                    : 0);
                const isItemOverbilled =
                  line.variance_status === "CRITICAL_OVERBILLING" ||
                  (line.overbilled_amount && line.overbilled_amount > 0) ||
                  pct > 100;
                const isWithheld = withheldItems.includes(line.item_number);

                return (
                  <tr
                    key={line.item_number}
                    className={`hover:bg-stone-50/80 transition-colors ${
                      isItemOverbilled ? "bg-crimson-50/30" : ""
                    }`}
                  >
                    <td className="py-2 px-2.5 font-bold text-charcoal-900">
                      {line.item_number}
                    </td>
                    <td className="py-2 px-2.5 font-sans font-medium text-charcoal-900 max-w-[150px]">
                      <div className="truncate">{line.description}</div>
                      {line.variance_notes && (
                        <div className="text-[9.5px] text-crimson-700 font-mono truncate">
                          {localizeCurrencyText(line.variance_notes, payAppData.currency, activeCurrency)}
                        </div>
                      )}
                    </td>
                    <td className="py-2 px-2.5 text-right tabular-nums whitespace-nowrap">
                      {formatCurrencyValue(line.scheduled_value, activeCurrency)}
                    </td>
                    <td className="py-2 px-2.5 text-right tabular-nums text-stone-500 whitespace-nowrap">
                      {formatCurrencyValue(line.previous_billed, activeCurrency)}
                    </td>
                    <td className="py-2 px-2.5 text-right tabular-nums font-semibold text-charcoal-900 whitespace-nowrap">
                      {formatCurrencyValue(line.current_billed, activeCurrency)}
                    </td>
                    <td className="py-2 px-2.5 text-right tabular-nums font-bold text-charcoal-900 whitespace-nowrap">
                      {formatCurrencyValue(totalBilled, activeCurrency)}
                    </td>
                    <td className="py-2 px-2.5 text-center whitespace-nowrap">
                      <span
                        className={`inline-block px-1.5 py-0.2 rounded text-[10px] font-bold ${
                          pct > 100
                            ? "bg-crimson-100 text-crimson-800 border border-crimson-300"
                            : pct >= 80
                            ? "bg-amber-100 text-amber-800"
                            : "bg-stone-100 text-stone-700"
                        }`}
                      >
                        {pct.toFixed(1)}%
                      </span>
                    </td>
                    <td className="py-2 px-2.5 text-center whitespace-nowrap">
                      {isItemOverbilled ? (
                        <span className="inline-flex items-center gap-1 text-[9.5px] font-bold bg-crimson-100 text-crimson-800 px-1.5 py-0.5 rounded border border-crimson-300">
                          <AlertTriangle className="w-2.5 h-2.5 text-crimson-600 shrink-0" />
                          <span>Overbilled +{formatCurrencyValue(line.overbilled_amount || 0, activeCurrency)}</span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[9.5px] font-bold bg-sage-100 text-sage-800 px-1.5 py-0.5 rounded border border-sage-300">
                          <CheckCircle2 className="w-2.5 h-2.5 text-sage-600 shrink-0" />
                          <span>Compliant</span>
                        </span>
                      )}
                    </td>
                    <td className="py-2 px-2.5 text-right whitespace-nowrap">
                      {isItemOverbilled && onWithholdItem && (
                        <button
                          type="button"
                          onClick={() => onWithholdItem(line.item_number)}
                          className={`text-[10px] font-mono font-semibold px-2 py-0.5 rounded transition-all whitespace-nowrap shadow-xs ${
                            isWithheld
                              ? "bg-[#2E7D5B] text-white hover:bg-[#25684b]"
                              : isDirector
                              ? "bg-[#1E2022] text-[#F7F5F2] hover:bg-[#2A2D30] hover:border-[#DFB13B] border border-[#1E2022]"
                              : "bg-crimson-600 text-white hover:bg-crimson-700"
                          }`}
                          title={isDirector ? "Authorize adjustment & withhold overbilled variance" : "Withhold variance"}
                        >
                          {isWithheld ? "Withheld ✓" : isDirector ? "Sign Off & Hold" : "Withhold"}
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Footer summary notes */}
        <div className="p-3 bg-stone-50 border-t border-stone-200 text-xs text-charcoal-700 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="font-bold text-charcoal-900 font-mono shrink-0">
              Billing Summary:
            </span>
            <span className="text-stone-600 font-sans">
              {isOverbilled
                ? `Overbilled variance of ${formatCurrencyValue(
                    payAppData.overbilled_amount ?? 0,
                    activeCurrency
                  )} flagged. Recommend issuing certified net payment of ${formatCurrencyValue(
                    payAppData.net_payment_recommended ?? 0,
                    activeCurrency
                  )} ${
                    hasLienWaiver
                      ? "with conditional partial lien waiver verified."
                      : "subject to receipt of executed partial lien waiver."
                  }`
                : `All Schedule of Values line items are within contract caps. Certified net payment of ${formatCurrencyValue(
                    payAppData.net_payment_recommended ?? 0,
                    activeCurrency
                  )} recommended.`}
            </span>
          </div>
          <span className="text-[10px] font-mono text-stone-500 shrink-0">
            AIA Document G702/G703 Verified
          </span>
        </div>
      </div>
    </div>
  );
}
