/**
 * Company Playbook Hydration & Service
 * 
 * Fetches organization commercial thresholds from GET /api/construction/playbooks,
 * matching against the active project contract standard (FIDIC, JCT, NEC, AIA, Bespoke).
 */

import { PlaybookSettings, CurrencyCode } from "./types";

export interface PlaybookHydrationResult {
  settings: PlaybookSettings;
  version: number;
  contractStandard: string;
  isCustom: boolean;
}

export const DEFAULT_PLAYBOOK_SETTINGS: PlaybookSettings = {
  currency: "USD",
  max_liquidated_damages_cap_pct: 10,
  allow_pay_if_paid: false,
  standard_overhead_markup_pct: 10,
  standard_profit_markup_pct: 5,
  min_general_liability_per_occurrence: 2000000,
  min_umbrella_liability: 5000000,
  standard_retention_pct: 10,
  notice_window_days: 7,
};

/**
 * Fetches and resolves the active playbook thresholds for a given contract standard.
 * If authenticated, the backend overlays saved CompanyPlaybookRecord thresholds.
 */
export async function fetchPlaybookForStandard(
  contractStandard: string,
  fallbackCurrency: CurrencyCode = "USD"
): Promise<PlaybookHydrationResult | null> {
  try {
    const res = await fetch("/api/construction/playbooks", {
      credentials: "include",
    });

    if (!res.ok) {
      return null;
    }

    const data = await res.json();
    if (!data || !data.playbooks) {
      return null;
    }

    const targetKey = contractStandard.toUpperCase();
    let matchedKey: string | null = null;

    for (const key of Object.keys(data.playbooks)) {
      if (key.toUpperCase() === targetKey) {
        matchedKey = key;
        break;
      }
    }

    const entry = matchedKey ? data.playbooks[matchedKey] : data.playbooks[contractStandard];
    if (!entry) {
      return null;
    }

    const resolvedSettings: PlaybookSettings = {
      currency: (entry.currency || entry.default_currency || fallbackCurrency) as string,
      max_liquidated_damages_cap_pct:
        typeof entry.max_liquidated_damages_cap_pct === "number"
          ? entry.max_liquidated_damages_cap_pct
          : DEFAULT_PLAYBOOK_SETTINGS.max_liquidated_damages_cap_pct,
      allow_pay_if_paid:
        typeof entry.allow_pay_if_paid === "boolean"
          ? entry.allow_pay_if_paid
          : DEFAULT_PLAYBOOK_SETTINGS.allow_pay_if_paid,
      standard_overhead_markup_pct:
        typeof entry.standard_overhead_markup_pct === "number"
          ? entry.standard_overhead_markup_pct
          : DEFAULT_PLAYBOOK_SETTINGS.standard_overhead_markup_pct,
      standard_profit_markup_pct:
        typeof entry.standard_profit_markup_pct === "number"
          ? entry.standard_profit_markup_pct
          : DEFAULT_PLAYBOOK_SETTINGS.standard_profit_markup_pct,
      min_general_liability_per_occurrence:
        typeof entry.min_general_liability_per_occurrence === "number"
          ? entry.min_general_liability_per_occurrence
          : DEFAULT_PLAYBOOK_SETTINGS.min_general_liability_per_occurrence,
      min_umbrella_liability:
        typeof entry.min_umbrella_liability === "number"
          ? entry.min_umbrella_liability
          : DEFAULT_PLAYBOOK_SETTINGS.min_umbrella_liability,
      standard_retention_pct:
        typeof entry.standard_retention_pct === "number"
          ? entry.standard_retention_pct
          : DEFAULT_PLAYBOOK_SETTINGS.standard_retention_pct,
      notice_window_days:
        typeof entry.notice_window_days === "number"
          ? entry.notice_window_days
          : DEFAULT_PLAYBOOK_SETTINGS.notice_window_days,
    };

    return {
      settings: resolvedSettings,
      version: entry.version ?? entry.active_version ?? 1,
      contractStandard: matchedKey || contractStandard,
      isCustom: !!entry.is_custom,
    };
  } catch {
    return null;
  }
}
