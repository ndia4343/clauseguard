"use client";

import React, { useState } from "react";
import { PlaybookSettings, CurrencyCode, UserRole } from "@/lib/types";
import { formatCurrencyValue, getCurrencySymbol } from "@/lib/constructionPresets";
import {
  X,
  Sliders,
  Shield,
  RefreshCw,
  Check,
  Lock,
  RotateCcw,
  AlertCircle,
} from "lucide-react";

interface PlaybookDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  currency: CurrencyCode | string;
  currentSettings: PlaybookSettings;
  onSaveSettings: (settings: PlaybookSettings) => void;
  activeRole?: UserRole;
  playbookVersion?: number;
  onRollbackVersion?: (targetVersion: number) => void;
  contractStandard?: string;
}

export function PlaybookDrawer({
  isOpen,
  onClose,
  currency,
  currentSettings,
  onSaveSettings,
  activeRole = "commercial_director",
  playbookVersion = 1,
  onRollbackVersion,
  contractStandard,
}: PlaybookDrawerProps) {
  const [settings, setSettings] = useState<PlaybookSettings>(currentSettings);
  const [isSaved, setIsSaved] = useState<boolean>(false);
  const [isDirty, setIsDirty] = useState<boolean>(false);
  const [showRollbackConfirm, setShowRollbackConfirm] = useState<boolean>(false);

  // Sync external changes (such as backend hydration) if user has no unsaved edits
  React.useEffect(() => {
    if (!isDirty) {
      setSettings(currentSettings);
    }
  }, [currentSettings, isDirty]);

  if (!isOpen) return null;

  const isDirector = activeRole === "commercial_director";

  const handleApply = () => {
    if (!isDirector) return;
    onSaveSettings(settings);
    setIsDirty(false);
    setIsSaved(true);
    setTimeout(() => {
      setIsSaved(false);
      onClose();
    }, 800);
  };

  const handleReset = () => {
    if (!isDirector) return;
    const defaults: PlaybookSettings = {
      currency: typeof currency === "string" ? currency : "USD",
      max_liquidated_damages_cap_pct: 10,
      allow_pay_if_paid: false,
      standard_overhead_markup_pct: 10,
      standard_profit_markup_pct: 5,
      min_general_liability_per_occurrence: 2000000,
      min_umbrella_liability: 5000000,
      standard_retention_pct: 10,
      notice_window_days: 7,
    };
    setSettings(defaults);
    setIsDirty(true);
  };

  const updateSetting = <K extends keyof PlaybookSettings>(key: K, value: PlaybookSettings[K]) => {
    setSettings((prev) => ({ ...prev, [key]: value }));
    setIsDirty(true);
  };

  return (
    <div className="fixed inset-0 z-50 overflow-hidden">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-charcoal-900/40 backdrop-blur-sm transition-opacity"
        onClick={onClose}
      />

      <div className="fixed inset-y-0 right-0 max-w-full flex pl-10">
        <div className="w-screen max-w-md bg-white border-l border-stone-200 shadow-2xl flex flex-col">
          {/* Drawer Header */}
          <div className="p-4 bg-stone-50 border-b border-stone-200 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="p-1.5 bg-charcoal-900 text-white rounded">
                <Sliders className="w-4 h-4 text-gold-400" />
              </div>
              <div>
                <div className="flex items-center gap-1.5 flex-wrap">
                  <h3 className="text-xs font-bold font-mono uppercase tracking-wider text-charcoal-900">
                    Company Playbook
                  </h3>
                  <span className="text-[9px] font-mono px-1.5 py-0.2 rounded bg-gold-100 text-gold-800 border border-gold-300 font-bold">
                    PRO
                  </span>
                  {contractStandard && (
                    <span className="text-[9px] font-mono px-1.5 py-0.2 rounded bg-stone-100 text-stone-700 border border-stone-300 font-bold uppercase">
                      {contractStandard}
                    </span>
                  )}
                  {isDirty && (
                    <span className="text-[9px] font-mono px-1.5 py-0.2 rounded bg-amber-100 text-amber-800 border border-amber-300 font-semibold">
                      Unsaved Edits
                    </span>
                  )}
                  {!isDirector && (
                    <span className="text-[9px] font-mono px-1.5 py-0.2 rounded bg-stone-200 text-stone-700 border border-stone-300 flex items-center gap-0.5">
                      <Lock className="w-2.5 h-2.5" />
                      Locked by Director
                    </span>
                  )}
                </div>
                <p className="text-[10px] text-stone-500 font-mono">
                  Custom Commercial Risk Thresholds & Ceilings
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded text-stone-400 hover:text-charcoal-900 hover:bg-stone-200 transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* Access Banner for non-directors */}
          {!isDirector && (
            <div className="p-2.5 bg-amber-50 border-b border-amber-200 text-amber-900 text-xs flex items-center gap-2 font-mono">
              <Lock className="w-3.5 h-3.5 text-amber-700 shrink-0" />
              <span>
                {activeRole === "site_project_manager"
                  ? "Director / QS Clearance Required: Risk ceilings are read-only."
                  : "Locked by Commercial Director: Read-only governance mode."}
              </span>
            </div>
          )}

          {/* Drawer Body */}
          <div className="flex-1 overflow-y-auto p-4 space-y-5 text-xs font-mono">
            {/* Active Governance Thresholds Summary Card */}
            <div className="p-3 bg-stone-50 border border-stone-200 rounded-lg space-y-2 text-[11px] font-mono shadow-xs">
              <div className="flex items-center justify-between text-stone-700 font-bold uppercase tracking-wider text-[10px]">
                <span className="flex items-center gap-1.5">
                  <Shield className="w-3.5 h-3.5 text-stone-600" />
                  <span>Enforced Risk Thresholds</span>
                </span>
                <span className="text-[9px] px-1.5 py-0.2 rounded bg-stone-200 text-stone-800 font-bold">
                  {contractStandard || "FIDIC"} • v{playbookVersion}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-[10.5px] pt-1 border-t border-stone-200/80">
                <div>
                  <span className="text-stone-500 block text-[9.5px]">LD Max Cap:</span>
                  <span className="font-bold text-charcoal-900">{settings.max_liquidated_damages_cap_pct}% of Contract</span>
                </div>
                <div>
                  <span className="text-stone-500 block text-[9.5px]">Pay-if-Paid:</span>
                  <span className={`font-bold ${settings.allow_pay_if_paid ? "text-amber-800" : "text-[#2E7D5B]"}`}>
                    {settings.allow_pay_if_paid ? "Allowed (Non-Standard)" : "Strictly Prohibited"}
                  </span>
                </div>
                <div>
                  <span className="text-stone-500 block text-[9.5px]">OH&P Ceilings:</span>
                  <span className="font-bold text-charcoal-900">{settings.standard_overhead_markup_pct}% OH / {settings.standard_profit_markup_pct}% Profit</span>
                </div>
                <div>
                  <span className="text-stone-500 block text-[9.5px]">Retainage / Notice:</span>
                  <span className="font-bold text-charcoal-900">{settings.standard_retention_pct}% / {settings.notice_window_days} Days</span>
                </div>
                <div className="col-span-2">
                  <span className="text-stone-500 block text-[9.5px]">Insurance Minima:</span>
                  <span className="font-bold text-charcoal-900">
                    GL {formatCurrencyValue(settings.min_general_liability_per_occurrence, currency)} • Umbrella {formatCurrencyValue(settings.min_umbrella_liability, currency)}
                  </span>
                </div>
              </div>
            </div>

            {/* 1. Liquidated Damages Cap */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label className="text-charcoal-900 font-semibold">
                  Liquidated Damages Max Cap
                </label>
                <span className="text-charcoal-800 font-bold font-mono">
                  {settings.max_liquidated_damages_cap_pct}% of Contract
                </span>
              </div>
              <input
                type="range"
                min="5"
                max="20"
                step="1"
                disabled={!isDirector}
                value={settings.max_liquidated_damages_cap_pct}
                onChange={(e) => updateSetting("max_liquidated_damages_cap_pct", Number(e.target.value))}
                className="w-full accent-charcoal-900 disabled:opacity-60"
              />
              <span className="text-[10px] text-stone-500 font-sans block">
                Flag any tender or subcontract where delay damages exceed this cumulative cap or are uncapped.
              </span>
            </div>

            {/* 2. Pay-if-Paid Prohibition */}
            <div className="pt-3 border-t border-stone-200 flex items-center justify-between">
              <div>
                <label className="text-charcoal-900 font-semibold block">
                  Prohibit Pay-If-Paid Clauses
                </label>
                <span className="text-[10px] text-stone-500 font-sans block max-w-[240px]">
                  Require owner insolvency risk to remain with the General Contractor.
                </span>
              </div>
              <input
                type="checkbox"
                disabled={!isDirector}
                checked={!settings.allow_pay_if_paid}
                onChange={(e) => updateSetting("allow_pay_if_paid", !e.target.checked)}
                className="w-4 h-4 accent-charcoal-900 rounded disabled:opacity-60"
              />
            </div>

            {/* 3. Markup Limits */}
            <div className="pt-3 border-t border-stone-200 space-y-3">
              <h4 className="text-[11px] font-bold uppercase tracking-wider text-charcoal-900">
                Variation & Change Order OH&P Ceilings
              </h4>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-[10px] text-stone-600 block mb-1">
                    Max Overhead Markup %
                  </label>
                  <input
                    type="number"
                    disabled={!isDirector}
                    value={settings.standard_overhead_markup_pct}
                    onChange={(e) => updateSetting("standard_overhead_markup_pct", Number(e.target.value))}
                    className="w-full p-2 border border-stone-200 rounded text-charcoal-900 bg-stone-50 focus:bg-white disabled:opacity-60"
                  />
                </div>

                <div>
                  <label className="text-[10px] text-stone-600 block mb-1">
                    Max Profit Markup %
                  </label>
                  <input
                    type="number"
                    disabled={!isDirector}
                    value={settings.standard_profit_markup_pct}
                    onChange={(e) => updateSetting("standard_profit_markup_pct", Number(e.target.value))}
                    className="w-full p-2 border border-stone-200 rounded text-charcoal-900 bg-stone-50 focus:bg-white disabled:opacity-60"
                  />
                </div>
              </div>
            </div>

            {/* 4. Insurance Minimum Limits */}
            <div className="pt-3 border-t border-stone-200 space-y-3">
              <h4 className="text-[11px] font-bold uppercase tracking-wider text-charcoal-900">
                Insurance Minimum Limits ({currency})
              </h4>

              <div>
                <label className="text-[10px] text-stone-600 block mb-1">
                  General Liability Per Occurrence ({getCurrencySymbol(currency).trim()})
                </label>
                <input
                  type="number"
                  step="500000"
                  disabled={!isDirector}
                  value={settings.min_general_liability_per_occurrence}
                  onChange={(e) => updateSetting("min_general_liability_per_occurrence", Number(e.target.value))}
                  className="w-full p-2 border border-stone-200 rounded text-charcoal-900 bg-stone-50 focus:bg-white tabular-nums disabled:opacity-60"
                />
              </div>

              <div>
                <label className="text-[10px] text-stone-600 block mb-1">
                  Umbrella / Excess Liability ({getCurrencySymbol(currency).trim()})
                </label>
                <input
                  type="number"
                  step="1000000"
                  disabled={!isDirector}
                  value={settings.min_umbrella_liability}
                  onChange={(e) => updateSetting("min_umbrella_liability", Number(e.target.value))}
                  className="w-full p-2 border border-stone-200 rounded text-charcoal-900 bg-stone-50 focus:bg-white tabular-nums disabled:opacity-60"
                />
              </div>
            </div>

            {/* 5. Retention & Notice Window */}
            <div className="pt-3 border-t border-stone-200 space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-[10px] text-stone-600 block mb-1">
                    Standard Retainage %
                  </label>
                  <input
                    type="number"
                    min="5"
                    max="10"
                    disabled={!isDirector}
                    value={settings.standard_retention_pct}
                    onChange={(e) => updateSetting("standard_retention_pct", Number(e.target.value))}
                    className="w-full p-2 border border-stone-200 rounded text-charcoal-900 bg-stone-50 focus:bg-white disabled:opacity-60"
                  />
                </div>

                <div>
                  <label className="text-[10px] text-stone-600 block mb-1">
                    Notice Window (Days)
                  </label>
                  <input
                    type="number"
                    min="2"
                    max="30"
                    disabled={!isDirector}
                    value={settings.notice_window_days}
                    onChange={(e) => updateSetting("notice_window_days", Number(e.target.value))}
                    className="w-full p-2 border border-stone-200 rounded text-charcoal-900 bg-stone-50 focus:bg-white disabled:opacity-60"
                  />
                </div>
              </div>
            </div>
          </div>

          {/* Version & Rollback Control */}
          <div className="bg-stone-100 border-t border-stone-200">
            {showRollbackConfirm ? (
              <div className="p-3 bg-amber-50 border-b border-amber-200 space-y-2 text-xs font-mono">
                <div className="font-bold text-amber-900 flex items-center gap-1.5">
                  <AlertCircle className="w-4 h-4 text-amber-700 shrink-0" />
                  <span>Confirm Rollback to v{playbookVersion - 1}?</span>
                </div>
                <p className="text-[11px] text-amber-800 font-sans leading-relaxed">
                  This will restore the prior active thresholds for <strong className="font-mono">{contractStandard || "FIDIC"}</strong> from the server governance ledger and re-score the contract.
                </p>
                <div className="flex items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => {
                      setShowRollbackConfirm(false);
                      if (onRollbackVersion) onRollbackVersion(playbookVersion - 1);
                    }}
                    className="px-3 py-1 rounded bg-amber-800 hover:bg-amber-900 text-white font-mono text-[11px] font-bold transition-all shadow-xs"
                  >
                    Confirm Rollback to v{playbookVersion - 1}
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowRollbackConfirm(false)}
                    className="px-2.5 py-1 rounded border border-amber-300 bg-white hover:bg-stone-50 text-stone-700 font-mono text-[11px] transition-all"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <div className="px-4 py-2 flex items-center justify-between text-xs font-mono text-stone-600">
                <span className="flex items-center gap-1.5">
                  <span>Governance Version:</span>
                  <span className="px-1.5 py-0.5 rounded bg-charcoal-900 text-gold-400 font-bold">
                    v{playbookVersion}
                  </span>
                  {contractStandard && (
                    <span className="text-[10px] text-stone-500 font-normal">
                      ({contractStandard})
                    </span>
                  )}
                </span>
                {isDirector && playbookVersion > 1 && onRollbackVersion && (
                  <button
                    type="button"
                    onClick={() => setShowRollbackConfirm(true)}
                    className="text-amber-800 hover:text-amber-950 font-semibold underline flex items-center gap-1 hover:bg-amber-100 px-1.5 py-0.5 rounded transition-colors"
                    title={`Roll back to Playbook v${playbookVersion - 1}`}
                  >
                    <RotateCcw className="w-3 h-3 text-amber-700" />
                    <span>Rollback to v{playbookVersion - 1}</span>
                  </button>
                )}
              </div>
            )}
          </div>

          {/* Drawer Footer */}
          <div className="p-4 bg-stone-50 border-t border-stone-200 flex items-center justify-between gap-2">
            {isDirector ? (
              <>
                <button
                  type="button"
                  onClick={handleReset}
                  className="text-xs font-mono text-stone-500 hover:text-charcoal-900 px-2.5 py-1.5 rounded hover:bg-stone-200 flex items-center gap-1 transition-colors"
                >
                  <RefreshCw className="w-3 h-3" />
                  <span>Defaults</span>
                </button>

                <button
                  type="button"
                  onClick={handleApply}
                  className="px-4 py-2 rounded text-xs font-mono font-bold bg-charcoal-900 text-white hover:bg-charcoal-800 flex items-center gap-1.5 transition-all shadow-sm"
                >
                  {isSaved ? (
                    <>
                      <Check className="w-4 h-4 text-sage-400" />
                      <span>Applied!</span>
                    </>
                  ) : (
                    <>
                      <Shield className="w-4 h-4 text-gold-400" />
                      <span>Apply & Re-Score Active Contract</span>
                    </>
                  )}
                </button>
              </>
            ) : (
              <div className="w-full text-center text-xs font-mono text-stone-500 py-1">
                Read-Only Governance Mode
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
