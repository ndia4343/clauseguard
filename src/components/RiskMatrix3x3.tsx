"use client";

import React from "react";
import { AuditFinding, CurrencyCode } from "@/lib/types";
import { formatCurrencyValue } from "@/lib/constructionPresets";

export function getExposureBand(amount?: number): "low" | "medium" | "high" {
  if (!amount || amount < 10000) return "low";
  if (amount <= 50000) return "medium";
  return "high";
}

export const EXPOSURE_BAND_LABELS: Record<string, string> = {
  low: "<10k",
  medium: "10-50k",
  high: ">50k",
};

interface RiskMatrix3x3Props {
  findings: AuditFinding[];
  currency?: CurrencyCode | string;
  onSelectCell?: (severity: string, exposure: string) => void;
  selectedCell?: { severity: string; exposure: string } | null;
  compact?: boolean;
}

export function RiskMatrix3x3({
  findings,
  currency = "USD",
  onSelectCell,
  selectedCell,
  compact = true,
}: RiskMatrix3x3Props) {
  const activeFindings = findings.filter((f) => !f.accepted && !f.director_signed_off);

  const severities: { key: "CRITICAL" | "HIGH" | "MODERATE"; label: string; short: string; color: string; badge: string }[] = [
    { key: "CRITICAL", label: "Critical", short: "Crit", color: "text-crimson-800", badge: "bg-crimson-50 text-crimson-800 border-crimson-200" },
    { key: "HIGH", label: "High", short: "High", color: "text-amber-800", badge: "bg-amber-50 text-amber-800 border-amber-200" },
    { key: "MODERATE", label: "Moderate", short: "Mod", color: "text-stone-700", badge: "bg-stone-100 text-stone-700 border-stone-200" },
  ];

  const exposureBands: { key: "low" | "medium" | "high"; label: string }[] = [
    { key: "low", label: "<10k" },
    { key: "medium", label: "10-50k" },
    { key: "high", label: ">50k" },
  ];

  const getCellFindings = (severity: string, band: string) => {
    return activeFindings.filter((f) => {
      const matchSev = f.severity === severity;
      const matchBand = getExposureBand(f.financial_exposure) === band;
      return matchSev && matchBand;
    });
  };

  const totalActiveExposure = activeFindings.reduce(
    (acc, f) => acc + (f.financial_exposure || 0),
    0
  );

  return (
    <div className="flex flex-col justify-between h-full bg-stone-50/70 border border-stone-200/80 rounded-md p-2 select-none">
      <div className="flex items-center justify-between gap-2 pb-1.5 mb-1.5 border-b border-stone-200/70 leading-none">
        <div className="flex items-center gap-1.5 shrink-0">
          <span
            className={`w-1.5 h-1.5 rounded-full ${
              totalActiveExposure > 0 ? "bg-crimson-500" : "bg-stone-300"
            }`}
          />
          <span className="text-[10px] font-mono font-bold uppercase tracking-wider text-charcoal-900 whitespace-nowrap">
            3×3 Exposure Grid
          </span>
        </div>
        <span
          className="text-[10px] font-mono font-semibold text-charcoal-700 whitespace-nowrap tabular-nums text-right truncate"
          title={`${formatCurrencyValue(totalActiveExposure, currency)} at Risk`}
        >
          {formatCurrencyValue(totalActiveExposure, currency)} at Risk
        </span>
      </div>

      <div className="flex-1 flex items-center justify-center">
        <table className="w-full text-center border-collapse">
          <thead>
            <tr>
              <th className="p-0 pb-0.5 text-[8.5px] font-mono uppercase text-stone-400 text-left w-10">
                Tier
              </th>
              {exposureBands.map((band) => (
                <th
                  key={band.key}
                  className="p-0 pb-0.5 text-[8.5px] font-mono uppercase text-stone-500 font-medium"
                >
                  {band.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {severities.map((sev) => (
              <tr key={sev.key}>
                <td className="p-0 text-left pr-1.5">
                  <span className={`inline-block px-1 py-0.5 rounded text-[8.5px] font-mono font-semibold border leading-none ${sev.badge}`}>
                    {sev.short}
                  </span>
                </td>
                {exposureBands.map((band) => {
                  const cellItems = getCellFindings(sev.key, band.key);
                  const count = cellItems.length;
                  const isSelected =
                    selectedCell?.severity === sev.key &&
                    selectedCell?.exposure === band.key;
                  const isInteractive = Boolean(onSelectCell) && (count > 0 || isSelected);

                  let cellStyle = "bg-white/80 text-stone-300 border-stone-200/60";
                  if (count > 0) {
                    if (sev.key === "CRITICAL") {
                      cellStyle = "bg-crimson-50 text-crimson-800 border-crimson-300 font-bold hover:bg-crimson-100";
                    } else if (sev.key === "HIGH") {
                      cellStyle = "bg-amber-50 text-amber-800 border-amber-300 font-bold hover:bg-amber-100";
                    } else {
                      cellStyle = "bg-stone-100 text-charcoal-800 border-stone-300 font-semibold hover:bg-stone-200";
                    }
                  }

                  return (
                    <td key={band.key} className="p-0.5">
                      {isInteractive ? (
                        <button
                          type="button"
                          onClick={() =>
                            onSelectCell?.(
                              isSelected ? "" : sev.key,
                              isSelected ? "" : band.key
                            )
                          }
                          className={`w-full h-5 rounded border text-[9.5px] font-mono leading-none transition-all flex items-center justify-center cursor-pointer ${cellStyle} ${
                            isSelected ? "ring-2 ring-charcoal-900 ring-offset-1" : ""
                          }`}
                          title={
                            isSelected
                              ? "Click to clear Exposure Grid filter"
                              : `Filter ${count} ${sev.label} provision(s) in ${band.label} band`
                          }
                        >
                          {count > 0 ? count : "—"}
                        </button>
                      ) : (
                        <div
                          className={`w-full h-5 rounded border text-[9.5px] font-mono leading-none flex items-center justify-center ${cellStyle}`}
                          title={`${count} ${sev.label} provision(s) in ${band.label} band`}
                        >
                          {count > 0 ? count : "—"}
                        </div>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
