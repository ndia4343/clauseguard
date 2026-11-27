"use client";

import React from "react";
import { AuditFinding, CurrencyCode } from "@/lib/types";
import { formatCurrencyValue } from "@/lib/constructionPresets";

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
  const getExposureBand = (amount?: number): "low" | "medium" | "high" => {
    if (!amount || amount < 10000) return "low";
    if (amount <= 50000) return "medium";
    return "high";
  };

  const activeFindings = findings.filter((f) => !f.accepted);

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
      <div className="flex items-center justify-between pb-1 mb-1 border-b border-stone-200/60 leading-none">
        <div className="flex items-center gap-1.5">
          <span className="w-1.5 h-1.5 rounded-full bg-crimson-500" />
          <span className="text-[10px] font-mono font-bold uppercase tracking-wider text-charcoal-900">
            3×3 Exposure Grid
          </span>
        </div>
        <span className="text-[10px] font-mono font-semibold text-charcoal-700">
          {formatCurrencyValue(totalActiveExposure, currency)} at Risk
        </span>
      </div>

      <div className="flex-1 flex items-center justify-center">
        <table className="w-full text-center border-collapse">
          <thead>
            <tr>
              <th className="p-0 text-[8.5px] font-mono uppercase text-stone-400 text-left w-9">
                Tier
              </th>
              {exposureBands.map((band) => (
                <th
                  key={band.key}
                  className="p-0 text-[8.5px] font-mono uppercase text-stone-500 font-medium"
                >
                  {band.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {severities.map((sev) => (
              <tr key={sev.key}>
                <td className="p-0 text-left pr-1">
                  <span className={`inline-block px-1 py-0.2 rounded text-[8.5px] font-mono font-semibold border ${sev.badge}`}>
                    {sev.short}
                  </span>
                </td>
                {exposureBands.map((band) => {
                  const cellItems = getCellFindings(sev.key, band.key);
                  const count = cellItems.length;
                  const isSelected =
                    selectedCell?.severity === sev.key &&
                    selectedCell?.exposure === band.key;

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
                      <button
                        type="button"
                        onClick={() =>
                          onSelectCell &&
                          onSelectCell(
                            isSelected ? "" : sev.key,
                            isSelected ? "" : band.key
                          )
                        }
                        className={`w-full h-4.5 py-0.5 rounded border text-[9.5px] font-mono leading-none transition-all flex items-center justify-center ${cellStyle} ${
                          isSelected ? "ring-1.5 ring-charcoal-900" : ""
                        }`}
                        title={`${count} ${sev.label} provisions in ${band.label} band`}
                      >
                        {count > 0 ? count : "—"}
                      </button>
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
