"use client";

import React, { useState, useEffect, useCallback } from "react";
import {
  AuditFinding,
  PushbackEmail,
  WorkflowModule,
  CurrencyCode,
  UserRole,
} from "@/lib/types";
import { formatCurrencyValue, localizeCurrencyText } from "@/lib/constructionPresets";
import {
  Send,
  Copy,
  Check,
  FileDown,
  Mail,
  Lock,
  RefreshCw,
  AlertCircle,
  Edit3,
} from "lucide-react";

interface PushbackCoPilotProps {
  initialDraft?: PushbackEmail;
  findings: AuditFinding[];
  module: WorkflowModule;
  currency: CurrencyCode | string;
  projectName: string;
  contractStandard?: string;
  withheldItems?: string[];
  overbilledAmount?: number;
  onDispatchEmail?: (email: { recipient: string; subject: string; body: string }) => void;
  activeRole?: UserRole;
  pendingDirectorSignOffCount?: number;
  isCleared?: boolean;
  auditId?: string;
  sourceCurrency?: string;
}

function cleanAmendmentLanguage(redlineText?: string): string {
  if (!redlineText) return "";
  let text = redlineText;

  if (text.includes("STRIKE:") || text.includes("INSERT:")) {
    const insertMatch = text.match(/INSERT:\s*['"]?([\s\S]*?)['"]?(?=\s*STRIKE:|\s*$)/i);
    const strikeMatch = text.match(/STRIKE:\s*['"]?([\s\S]*?)['"]?(?=\s*INSERT:|\s*$)/i);

    if (insertMatch && strikeMatch) {
      return `Delete: "${strikeMatch[1].trim()}"\nReplace With: "${insertMatch[1].trim()}"`;
    } else if (insertMatch) {
      return `Add: "${insertMatch[1].trim()}"`;
    } else if (strikeMatch) {
      return `Delete: "${strikeMatch[1].trim()}"`;
    }
  }

  return text
    .replace(/<del>([\s\S]*?)<\/del>/g, '[Delete: "$1"]')
    .replace(/<ins>([\s\S]*?)<\/ins>/g, '[Insert: "$1"]');
}

/**
 * Pure generator for standard contractual qualification draft text based on active findings.
 */
function buildGeneratedDraft(
  module: WorkflowModule,
  projectName: string,
  findings: AuditFinding[],
  acceptedFindings: AuditFinding[],
  overbilledAmount: number,
  currency: CurrencyCode | string,
  isCleared: boolean,
  sourceCurrency?: string
): { subject: string; bodyText: string } {
  const loc = (val?: string | null) => localizeCurrencyText(val, sourceCurrency, String(currency));
  if (isCleared || (findings.length === 0 && (!overbilledAmount || overbilledAmount === 0))) {
    return {
      subject: "Awaiting Document or Preset Selection",
      bodyText: "Upload a document or select a contract template to generate a commercial transmittal",
    };
  }

  let generatedSubject = `Commercial Rider & Tender Qualifications — ${projectName}`;
  let intro = "";
  let itemsBlock = "";
  let closing = "";

  if (module === "subcontract_tender") {
    generatedSubject = `Commercial Rider & Formal Qualifications — ${projectName}`;
    intro = `Dear Commercial Management Team,\n\nWe have completed our commercial and risk governance review of the subcontract tender documents for ${projectName}. While our team is prepared to execute this package, our pricing and surety bonding are strictly contingent on standard commercial risk allocation.\n\nPlease find our required Tender Qualifications and Commercial Rider provisions below:`;

    if (acceptedFindings.length > 0) {
      itemsBlock = acceptedFindings
        .map((f, i) => {
          const cleanLang = cleanAmendmentLanguage(loc(f.suggested_redline));
          return `ARTICLE ${i + 1}: ${loc(f.issue_title).toUpperCase()}\n• Clause Category: ${f.category}\n• Commercial Qualification: ${loc(f.commercial_impact)}\n• Agreed Amendment Language:\n${cleanLang}`;
        })
        .join("\n\n");
    } else {
      itemsBlock = findings
        .slice(0, 3)
        .map(
          (f, i) =>
            `ARTICLE ${i + 1}: ${loc(f.issue_title)}\n• Commercial Qualification: ${loc(f.commercial_impact)}\n• Required Adjustment: ${loc(f.recommended_action)}`
        )
        .join("\n\n");
    }

    closing = `\nPlease confirm formal acceptance of these qualifications for incorporation as Schedule "E" (Commercial Rider) to the subcontract agreement prior to final countersignature.\n\nRespectfully,\nCommercial Director & Chief Estimator\nContracts & Risk Management Department`;
  } else if (module === "change_order") {
    generatedSubject = `Response to Variation Proposal & Scope Evaluation — ${projectName}`;
    intro = `Dear Project Management Team,\n\nWe have audited the submitted Variation / Change Order Proposal for ${projectName} in accordance with the baseline Scope of Work and contract markup ceilings. Our evaluation certifies the following contract adjustments:`;

    if (acceptedFindings.length > 0) {
      itemsBlock = acceptedFindings
        .map((f, i) => {
          const redlinePart = f.suggested_redline
            ? `\n• Agreed Amendment Language:\n${cleanAmendmentLanguage(loc(f.suggested_redline))}`
            : "";
          return `ADJUSTMENT ${i + 1}: ${loc(f.issue_title)}\n• Contract Ground: ${loc(f.commercial_impact)}\n• Certified Revision: ${loc(f.recommended_action)}${redlinePart}`;
        })
        .join("\n\n");
    } else {
      itemsBlock = `ADJUSTMENT 1: Overhead & Profit capped at contract ceiling (10% OH + 5% Profit).\nADJUSTMENT 2: Hoisting & equipment positioning are inclusive within base trade package.\nADJUSTMENT 3: Extension of Time requires contemporaneous critical-path delay fragment.`;
    }

    closing = `\nPlease deliver a revised Change Order form incorporating these adjustments for counter-execution.\n\nBest regards,\nLead Quantity Surveyor & Commercial Controller`;
  } else if (module === "coi_compliance") {
    generatedSubject = `Site Mobilization Hold Notice — Insurance Endorsement Requirements — ${projectName}`;
    intro = `Dear Subcontractor Compliance Representative,\n\nOur insurance audit for the submitted Certificate of Liability Insurance (ACORD 25) for ${projectName} indicates that site clearance is currently on HOLD pending receipt of the following mandatory endorsements:`;

    const unaddressed = findings.filter((f) => !f.accepted && !f.director_signed_off);
    if (unaddressed.length > 0) {
      itemsBlock = unaddressed
        .map(
          (f, i) =>
            `DEFICIENCY ${i + 1}: ${loc(f.issue_title)}\n• Policy Gap: ${loc(f.commercial_impact)}\n• Required Endorsement: ${loc(f.recommended_action)}`
        )
        .join("\n\n");
    } else {
      itemsBlock = `All statutory insurance limits and required endorsements have been verified. Subcontractor is cleared for site mobilization.`;
    }

    closing = `\nIn accordance with project site safety protocols, site security badges and access will not be issued until an updated Certificate reflecting these exact endorsements is provided.\n\nSincerely,\nCommercial Governance & Project Risk Controller`;
  } else if (module === "pay_application") {
    generatedSubject = `AIA G702 / G703 Payment Certificate & Valuation Notice — ${projectName}`;
    intro = `Dear Project Accountant & Commercial Controller,\n\nWe have completed our commercial schedule valuation for Payment Application #06 for ${projectName}.`;

    if (overbilledAmount > 0) {
      itemsBlock = `1. Overbilling Adjustment: Overbilled Schedule of Values line items exceed approved scheduled values by ${formatCurrencyValue(
        overbilledAmount,
        currency
      )}. Affected lines have been adjusted to certified field completion.\n2. Contract Retainage: 10% retainage withheld in accordance with General Conditions.\n3. Net Certified Payment: Certified for payment subject to receipt of executed partial statutory lien release.`;
    } else {
      itemsBlock = `All Schedule of Values line items are certified as compliant with field milestone progress. 10% retainage withheld. Net certified amount approved for voucher issuance.`;
    }

    closing = `\nPlease provide the signed conditional lien waiver to facilitate payment disbursement.\n\nSincerely,\nProject Owner Representative & Senior Project Controller`;
  }

  return {
    subject: generatedSubject,
    bodyText: `${intro}\n\n${itemsBlock}\n\n${closing}`,
  };
}

export function PushbackCoPilot({
  initialDraft,
  findings,
  module,
  currency,
  projectName,
  contractStandard = "AIA",
  withheldItems = [],
  overbilledAmount = 0,
  onDispatchEmail,
  activeRole = "commercial_director",
  pendingDirectorSignOffCount,
  isCleared = false,
  auditId,
  sourceCurrency,
}: PushbackCoPilotProps) {
  const [recipientRole, setRecipientRole] = useState<string>(
    initialDraft?.recipient || "Commercial Director — Main Contractor"
  );
  const [recipientEmail, setRecipientEmail] = useState<string>("commercial@contractor.com");
  const [emailError, setEmailError] = useState<string | null>(null);
  const [tone, setTone] = useState<string>("Firm & Contractual (Standard)");

  // Dirty state shield: tracks whether user has manually edited subject or body
  const [isDirty, setIsDirty] = useState<boolean>(false);
  const [subject, setSubject] = useState<string>(
    `Commercial Rider & Tender Qualifications — ${projectName}`
  );
  const [bodyText, setBodyText] = useState<string>("");

  const [isCopied, setIsCopied] = useState<boolean>(false);
  const [isSending, setIsSending] = useState<boolean>(false);
  const [dispatchStatus, setDispatchStatus] = useState<string | null>(null);

  const acceptedFindings = findings.filter((f) => f.accepted || f.director_signed_off);

  const isDirector = activeRole === "commercial_director";
  const isSitePM = activeRole === "site_project_manager";

  // Compute pending critical/high items awaiting sign off
  const gatedAwaitingCount =
    pendingDirectorSignOffCount !== undefined
      ? pendingDirectorSignOffCount
      : findings.filter(
          (f) =>
            (f.severity === "CRITICAL" || f.severity === "HIGH" || !!f.requires_director_sign_off) &&
            !f.director_signed_off
        ).length;

  const isDispatchLocked = isCleared || isSitePM || (!isDirector && gatedAwaitingCount > 0);

  // Sync draft from findings ONLY when the user has not made manual edits
  useEffect(() => {
    if (isDirty) {
      // User manual edits are protected from automatic overwrite!
      return;
    }

    const draft = buildGeneratedDraft(
      module,
      projectName,
      findings,
      acceptedFindings,
      overbilledAmount,
      currency,
      isCleared,
      sourceCurrency
    );
    setSubject(draft.subject);
    setBodyText(draft.bodyText);
  }, [
    module,
    projectName,
    acceptedFindings,
    findings,
    overbilledAmount,
    currency,
    isCleared,
    isDirty,
    sourceCurrency,
  ]);

  // Re-sync explicitly requested by user
  const handleResyncFromAmendments = useCallback(() => {
    const draft = buildGeneratedDraft(
      module,
      projectName,
      findings,
      acceptedFindings,
      overbilledAmount,
      currency,
      isCleared,
      sourceCurrency
    );
    setSubject(draft.subject);
    setBodyText(draft.bodyText);
    setIsDirty(false);
  }, [module, projectName, findings, acceptedFindings, overbilledAmount, currency, isCleared, sourceCurrency]);

  const handleCopy = () => {
    const fullText = `To: ${recipientRole} <${recipientEmail}>\nSubject: ${subject}\n\n${bodyText}`;
    navigator.clipboard.writeText(fullText);
    setIsCopied(true);
    setTimeout(() => setIsCopied(false), 2000);
  };

  const handleDispatch = async () => {
    if (isDispatchLocked) return;

    // Strict email format validation
    const trimmedEmail = recipientEmail.trim();
    const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!trimmedEmail || !emailPattern.test(trimmedEmail)) {
      setEmailError("Please enter a valid recipient email address (e.g. contracts@domain.com)");
      return;
    }
    setEmailError(null);

    setIsSending(true);
    setDispatchStatus("Dispatching formal qualification transmittal...");

    try {
      const response = await fetch("/api/send-brief", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          audit_id: auditId || undefined,
          project_name: projectName,
          recipient_email: trimmedEmail,
          subject: subject,
          body: bodyText,
          contract_standard: contractStandard || "AIA",
          executive_summary: bodyText.slice(0, 300),
          risk_grade: "B+",
          top_findings: acceptedFindings.map((f) => ({
            category: f.category,
            impact: f.commercial_impact,
            action: f.recommended_action,
          })),
        }),
      });

      if (response.ok) {
        const data = await response.json().catch(() => null);
        if (data?.webhook_dispatched) {
          setDispatchStatus("Dispatched via Email Webhook");
        } else {
          setDispatchStatus(
            data?.delivery_status || "Logged to Governance Trail (Email Webhook Not Configured)"
          );
        }
      } else if (response.status === 403) {
        const err = await response.json().catch(() => ({}));
        setDispatchStatus(
          `BLOCKED (403): ${
            err.detail || "Unresolved findings require independent Commercial Director sign-off."
          }`
        );
      } else if (response.status === 401) {
        setDispatchStatus(
          "UNAUTHENTICATED (401): Please sign in with a verified session to dispatch transmittals."
        );
      } else {
        const err = await response.json().catch(() => ({}));
        setDispatchStatus(`Dispatch error (${response.status}): ${err.detail || "Transmittal failed."}`);
      }
    } catch {
      setDispatchStatus("Transmittal failed to dispatch (network error).");
    } finally {
      setIsSending(false);
      setTimeout(() => setDispatchStatus(null), 7000);
    }
  };

  const handleDownload = () => {
    const fullText = `To: ${recipientRole} <${recipientEmail}>\nSubject: ${subject}\nDate: ${new Date().toLocaleDateString()}\n\n${bodyText}`;
    const blob = new Blob([fullText], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `Commercial_Rider_${projectName.replace(/[^a-zA-Z0-9]/g, "_")}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="bg-white border border-[#E4DFD8] rounded-lg shadow-sm p-3.5 flex flex-col h-full">
      {/* Transmittal Header */}
      <div className="flex items-center justify-between pb-2.5 border-b border-[#E4DFD8]">
        <div className="flex items-center gap-2">
          <div className="p-1.5 bg-[#1E2022] text-white rounded">
            <Mail className="w-3.5 h-3.5 text-[#DFB13B]" />
          </div>
          <div>
            <h3 className="text-xs font-bold font-mono uppercase tracking-wider text-[#1E2022]">
              Commercial Transmittal & Rider
            </h3>
            <span className="text-[10px] text-stone-500 font-sans block">
              Formal Contract Rider & Tender Qualifications
            </span>
          </div>
        </div>

        {/* State Badges: Amendments Count + Dirty Edits Badge */}
        <div className="flex items-center gap-1.5">
          {isDirty && (
            <span
              className="text-[9.5px] font-mono px-2 py-0.5 rounded bg-amber-50 border border-amber-300 text-amber-900 flex items-center gap-1 font-semibold"
              title="Manual edits in place. Automatic overwrite is paused."
            >
              <Edit3 className="w-2.5 h-2.5 text-amber-700" />
              <span>Custom Draft</span>
            </span>
          )}
          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#FCF6E3] border border-[#C69320] text-[#8C6510] font-semibold">
            {acceptedFindings.length} Amendments
          </span>
        </div>
      </div>

      {/* Recipient Role & Negotiation Posture */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 mt-2.5 text-xs font-mono">
        <div>
          <label className="text-[9.5px] uppercase text-stone-500 font-semibold block mb-0.5">
            Recipient Entity / Role
          </label>
          <select
            value={recipientRole}
            onChange={(e) => setRecipientRole(e.target.value)}
            disabled={isSitePM}
            className="w-full text-xs font-sans p-1.5 rounded border border-[#E4DFD8] bg-stone-50 text-[#1E2022] focus:outline-none focus:ring-1 focus:ring-[#1E2022] disabled:opacity-60"
          >
            <option value="Commercial Director — Main Contractor">
              Commercial Director — Main Contractor
            </option>
            <option value="Project Owner Representative — Client Group">
              Project Owner Representative — Client Group
            </option>
            <option value="Lead Quantity Surveyor — Subcontractor Entity">
              Lead Quantity Surveyor — Subcontractor Entity
            </option>
            <option value="Commercial Risk Officer — Trade Partner">
              Commercial Risk Officer — Trade Partner
            </option>
            <option value="Insurance Broker & Compliance Officer">
              Insurance Broker & Compliance Officer
            </option>
          </select>
        </div>

        <div>
          <label className="text-[9.5px] uppercase text-stone-500 font-semibold block mb-0.5">
            Negotiation Posture
          </label>
          <select
            value={tone}
            onChange={(e) => setTone(e.target.value)}
            disabled={isSitePM}
            className="w-full text-xs font-sans p-1.5 rounded border border-[#E4DFD8] bg-stone-50 text-[#1E2022] focus:outline-none focus:ring-1 focus:ring-[#1E2022] disabled:opacity-60"
          >
            <option value="Firm & Contractual (Standard)">Firm & Contractual</option>
            <option value="Collaborative Trade Partner">Collaborative Partner</option>
            <option value="Formal Reservation of Rights">Formal Reservation of Rights</option>
            <option value="Executive Counter-Offer">Executive Counter-Offer</option>
          </select>
        </div>
      </div>

      {/* Validated Recipient Email Field */}
      <div className="mt-2 text-xs font-mono">
        <label className="text-[9.5px] uppercase text-stone-500 font-semibold block mb-0.5 flex items-center justify-between">
          <span>Recipient Email Address</span>
          {emailError && (
            <span className="text-[9.5px] text-crimson-700 font-semibold lowercase flex items-center gap-0.5">
              <AlertCircle className="w-2.5 h-2.5" />
              {emailError}
            </span>
          )}
        </label>
        <input
          type="email"
          value={recipientEmail}
          onChange={(e) => {
            setRecipientEmail(e.target.value);
            if (emailError) setEmailError(null);
          }}
          disabled={isSitePM}
          placeholder="e.g. commercial.director@contractor.com"
          className={`w-full text-xs font-mono p-1.5 rounded border bg-white text-[#1E2022] focus:outline-none focus:ring-1 focus:ring-[#1E2022] disabled:opacity-60 ${
            emailError ? "border-crimson-400 bg-crimson-50/20" : "border-[#E4DFD8]"
          }`}
        />
      </div>

      {/* Subject Line & Re-sync Trigger */}
      <div className="mt-2">
        <div className="flex items-center justify-between mb-0.5">
          <label className="text-[9.5px] font-mono uppercase text-stone-500 font-semibold block">
            Subject Line
          </label>
          {isDirty && (
            <button
              type="button"
              onClick={handleResyncFromAmendments}
              className="text-[9.5px] font-mono text-[#8C6510] hover:text-[#1E2022] flex items-center gap-1 font-semibold underline transition-colors"
              title="Discard custom draft edits and regenerate from currently approved clause amendments"
            >
              <RefreshCw className="w-2.5 h-2.5 text-[#C69320]" />
              <span>Re-sync from Approved Amendments</span>
            </button>
          )}
        </div>
        <input
          type="text"
          value={subject}
          onChange={(e) => {
            setSubject(e.target.value);
            setIsDirty(true);
          }}
          disabled={isSitePM}
          className="w-full text-xs font-mono p-1.5 rounded border border-[#E4DFD8] bg-white text-[#1E2022] focus:outline-none focus:ring-1 focus:ring-[#1E2022] disabled:opacity-60"
        />
      </div>

      {/* Transmittal Text Area (with Dirty-Tracking) */}
      <div className="mt-2 flex-1 flex flex-col min-h-[300px]">
        <textarea
          value={bodyText}
          onChange={(e) => {
            setBodyText(e.target.value);
            setIsDirty(true);
          }}
          disabled={isSitePM}
          rows={14}
          placeholder="Draft commercial transmittal content..."
          className="w-full flex-1 p-2.5 text-xs leading-relaxed rounded border border-[#E4DFD8] bg-stone-50/50 text-[#1E2022] focus:outline-none focus:ring-1 focus:ring-[#1E2022] resize-none font-sans disabled:opacity-75"
        />
      </div>

      {/* Maker-Checker Dispatch Warning / Gate Banner */}
      {isDispatchLocked && (
        <div className="mt-2 p-2 rounded bg-[#FEF7EC] border border-[#D9822B] text-[#8C531B] text-xs font-mono flex items-start gap-2">
          <Lock className="w-3.5 h-3.5 text-[#D9822B] shrink-0 mt-0.5" />
          <div className="leading-snug">
            {isSitePM ? (
              <span>
                Site Project Manager mode: external transmittal dispatch requires Commercial Director or Senior QS clearance.
              </span>
            ) : (
              <span>
                Awaiting Commercial Director sign-off on <strong>{gatedAwaitingCount}</strong> critical item(s) before external dispatch.
              </span>
            )}
          </div>
        </div>
      )}

      {/* Dispatch Status Notification */}
      {dispatchStatus && (
        <div className="mt-2 p-1.5 rounded bg-stone-100 border border-stone-300 text-[#1E2022] text-xs font-mono flex items-center gap-1.5">
          <Check className="w-3.5 h-3.5 text-[#2E7D5B]" />
          <span>{dispatchStatus}</span>
        </div>
      )}

      {/* Action Footer */}
      <div className="mt-2.5 pt-2.5 border-t border-[#E4DFD8] flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={handleCopy}
            className="px-2.5 py-1.5 rounded text-xs font-mono font-semibold border border-[#E4DFD8] bg-white text-[#1E2022] hover:bg-stone-50 flex items-center gap-1.5 transition-all shadow-sm"
          >
            {isCopied ? (
              <>
                <Check className="w-3.5 h-3.5 text-[#2E7D5B]" />
                <span>Copied!</span>
              </>
            ) : (
              <>
                <Copy className="w-3.5 h-3.5 text-stone-500" />
                <span>Copy Letter</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={handleDownload}
            className="px-2 py-1.5 rounded text-xs font-mono text-stone-600 hover:text-[#1E2022] hover:bg-stone-100 flex items-center gap-1 transition-all"
            title="Download Plain Text"
          >
            <FileDown className="w-3.5 h-3.5" />
            <span>.TXT</span>
          </button>

          {isDirty && (
            <button
              type="button"
              onClick={handleResyncFromAmendments}
              className="px-2 py-1.5 rounded text-[11px] font-mono text-[#8C6510] hover:text-[#1E2022] hover:bg-[#FCF6E3] border border-[#E5C87A] flex items-center gap-1 transition-all"
              title="Re-sync draft with all approved findings"
            >
              <RefreshCw className="w-3 h-3 text-[#C69320]" />
              <span>Re-sync</span>
            </button>
          )}
        </div>

        <button
          type="button"
          onClick={handleDispatch}
          disabled={isDispatchLocked || isSending || isCleared}
          className={`px-3.5 py-1.5 rounded text-xs font-mono font-semibold flex items-center gap-1.5 transition-all shadow-sm ${
            isDispatchLocked
              ? "bg-stone-200 text-stone-400 border border-stone-300 cursor-not-allowed"
              : "bg-[#1E2022] text-white hover:bg-[#2A2D30] hover:border-[#DFB13B]"
          }`}
          title={
            isCleared
              ? "Upload a document or select a contract template first"
              : isDispatchLocked
              ? `${gatedAwaitingCount} Critical/High provision(s) await Commercial Director authorization`
              : `Dispatch formal qualifications transmittal to ${recipientEmail}`
          }
        >
          {isCleared ? (
            <>
              <Lock className="w-3.5 h-3.5 text-stone-400" />
              <span>Awaiting Document</span>
            </>
          ) : isDispatchLocked ? (
            <>
              <Lock className="w-3.5 h-3.5 text-stone-400" />
              <span>Dispatch Locked ({gatedAwaitingCount} Pending)</span>
            </>
          ) : (
            <>
              <Send className="w-3.5 h-3.5 text-[#DFB13B]" />
              <span>{isSending ? "Dispatching..." : "Dispatch Transmittal"}</span>
            </>
          )}
        </button>
      </div>

      {isDispatchLocked && !isCleared && (
        <div className="mt-2 text-[11px] font-mono text-amber-900 bg-amber-50 border border-amber-300 rounded px-2.5 py-1.5 flex items-center gap-1.5">
          <Lock className="w-3.5 h-3.5 text-amber-700 shrink-0" />
          <span>
            {isSitePM
              ? "Dispatch locked: Site Project Manager has view-only permissions."
              : `Dispatch locked: ${gatedAwaitingCount} ${
                  gatedAwaitingCount === 1
                    ? "Critical/High provision awaits"
                    : "Critical/High provisions await"
                } Commercial Director authorization.`}
          </span>
        </div>
      )}
    </div>
  );
}
