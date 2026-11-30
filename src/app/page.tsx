"use client";

import React, { useState, useRef, useEffect } from "react";
import { ClauseGuardLogo } from "@/components/ClauseGuardLogo";
import { RiskMatrix3x3 } from "@/components/RiskMatrix3x3";
import { ClauseAuditFeed } from "@/components/ClauseAuditFeed";
import { SOVTable } from "@/components/SOVTable";
import { PushbackCoPilot } from "@/components/PushbackCoPilot";
import { PlaybookDrawer } from "@/components/PlaybookDrawer";
import { ExecutiveExportModal } from "@/components/ExecutiveExportModal";
import { TeamAccessDrawer } from "@/components/TeamAccessDrawer";
import { AuditHistoryDrawer } from "@/components/AuditHistoryDrawer";

import {
  WorkflowModule,
  CurrencyCode,
  ConstructionAuditResponse,
  PayAppAuditResult,
  PlaybookSettings,
  ProjectOption,
  UserRole,
  TeamMember,
  GovernanceAuditEntry,
  AuditFinding,
} from "@/lib/types";

import {
  PROJECT_OPTIONS,
  PORTFOLIO_PROJECT_OPTION,
  INITIAL_TEAM_ROSTER,
  INITIAL_GOVERNANCE_AUDIT_TRAIL,
  CURRENCY_LIST,
  formatCurrencyValue,
  SUBCONTRACT_PRESETS,
  CHANGE_ORDER_PRESETS,
  COI_PRESETS,
  PAY_APP_PRESET,
} from "@/lib/constructionPresets";

import {
  Upload,
  Sliders,
  FileDown,
  RefreshCw,
  Users,
  RotateCcw,
  FolderArchive,
  AlertCircle,
} from "lucide-react";

import {
  validateUploadFile,
  readTextFileAsync,
  parseSOVFromDelimitedText,
  PDF_DOCX_BLOCKED_MESSAGE,
} from "@/lib/uploadGuardrail";
import { fetchPlaybookForStandard } from "@/lib/playbookService";
import {
  calculateDynamicHoursSaved,
  formatHonestComplianceRating,
} from "@/lib/telemetryHelper";

export default function ClauseGuardPage() {
  // Active User Role (RBAC)
  const [activeRole, setActiveRole] = useState<UserRole>("commercial_director");

  // Authenticated Session State (Stage 5 Server-Side RBAC & Gated Demo Mode)
  const [authSession, setAuthSession] = useState<{
    isAuthenticated: boolean;
    isDemoAuth: boolean;
    user: {
      user_id: string;
      org_id: string;
      role: UserRole;
      name: string;
      email: string;
    } | null;
    error: string | null;
  }>({
    isAuthenticated: false,
    isDemoAuth: false,
    user: null,
    error: null,
  });
  const [authNotification, setAuthNotification] = useState<string | null>(null);
  const [playbookVersion, setPlaybookVersion] = useState<number>(1);

  // Probe server session or initiate gated demo login on load
  useEffect(() => {
    let isMounted = true;
    async function verifyOrInitSession() {
      try {
        const meRes = await fetch("/api/auth/me", { credentials: "include" });
        if (meRes.ok) {
          const meData = await meRes.json();
          if (isMounted) {
            setAuthSession({
              isAuthenticated: true,
              isDemoAuth: true,
              user: meData,
              error: null,
            });
            if (meData.role) setActiveRole(meData.role as UserRole);
          }
          return;
        }

        const demoRes = await fetch("/api/auth/demo-login", {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ demo_account_id: "demo_director" }),
        });
        if (demoRes.ok) {
          const demoData = await demoRes.json();
          if (isMounted) {
            setAuthSession({
              isAuthenticated: true,
              isDemoAuth: true,
              user: demoData,
              error: null,
            });
            setActiveRole("commercial_director");
          }
        } else {
          const errData = await demoRes.json().catch(() => ({}));
          if (isMounted) {
            setAuthSession({
              isAuthenticated: false,
              isDemoAuth: false,
              user: null,
              error: errData.detail || "Production IdP session required. Demo auth is disabled.",
            });
          }
        }
      } catch {
        if (isMounted) {
          setAuthSession({
            isAuthenticated: false,
            isDemoAuth: false,
            user: null,
            error: "Authentication service offline or unreachable.",
          });
        }
      }
    }
    verifyOrInitSession();
    return () => {
      isMounted = false;
    };
  }, []);

  // Server-verified role switching via gated demo endpoint
  const handleRoleSwitch = async (targetRole: UserRole) => {
    const roleAccountMap: Record<UserRole, string> = {
      commercial_director: "demo_director",
      quantity_surveyor: "demo_qs",
      site_project_manager: "demo_pm",
    };
    const demoId = roleAccountMap[targetRole];
    try {
      const res = await fetch("/api/auth/demo-login", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ demo_account_id: demoId }),
      });
      if (res.ok) {
        const data = await res.json();
        setActiveRole(targetRole);
        setAuthSession({
          isAuthenticated: true,
          isDemoAuth: true,
          user: data,
          error: null,
        });
        setAuthNotification(`Signed session active: ${data.name} [${data.role}]`);
        setTimeout(() => setAuthNotification(null), 4000);
      } else {
        const err = await res.json().catch(() => ({}));
        setAuthNotification(`Role switch rejected (${res.status}): ${err.detail || "Demo auth disabled in production."}`);
        setTimeout(() => setAuthNotification(null), 6000);
      }
    } catch (e: any) {
      setAuthNotification(`Role switch error: ${e.message}`);
      setTimeout(() => setAuthNotification(null), 5000);
    }
  };

  // Global Workspace State
  const [activeModule, setActiveModule] = useState<WorkflowModule>("subcontract_tender");
  const [selectedProject, setSelectedProject] = useState<ProjectOption>(PROJECT_OPTIONS[0]);
  const [currency, setCurrency] = useState<CurrencyCode>("USD");
  const [isSamplePresetMode, setIsSamplePresetMode] = useState<boolean>(true);
  const [isAuditCleared, setIsAuditCleared] = useState<boolean>(false);

  // Team & Governance State
  const [isTeamDrawerOpen, setIsTeamDrawerOpen] = useState<boolean>(false);
  const [teamMembers, setTeamMembers] = useState<TeamMember[]>(INITIAL_TEAM_ROSTER);
  const [auditTrail, setAuditTrail] = useState<GovernanceAuditEntry[]>(
    INITIAL_GOVERNANCE_AUDIT_TRAIL
  );

  // Playbook Thresholds State
  const [isPlaybookOpen, setIsPlaybookOpen] = useState<boolean>(false);
  const [isExportModalOpen, setIsExportModalOpen] = useState<boolean>(false);
  const [isPlaybookDirty, setIsPlaybookDirty] = useState<boolean>(false);
  const [isDragOver, setIsDragOver] = useState<boolean>(false);
  const [playbookSettings, setPlaybookSettings] = useState<PlaybookSettings>({
    currency: "USD",
    max_liquidated_damages_cap_pct: 10,
    allow_pay_if_paid: false,
    standard_overhead_markup_pct: 10,
    standard_profit_markup_pct: 5,
    min_general_liability_per_occurrence: 2000000,
    min_umbrella_liability: 5000000,
    standard_retention_pct: 10,
    notice_window_days: 7,
  });

  // Hydrate playbook settings from GET /api/construction/playbooks on initial load and contract standard changes
  useEffect(() => {
    if (isPlaybookDirty) {
      // Never overwrite unsaved user edits!
      return;
    }
    let isMounted = true;
    async function hydratePlaybookSettings() {
      const result = await fetchPlaybookForStandard(selectedProject.contract_standard, currency);
      if (isMounted && result) {
        setPlaybookSettings(result.settings);
        setPlaybookVersion(result.version);
      }
    }
    hydratePlaybookSettings();
    return () => {
      isMounted = false;
    };
  }, [selectedProject.contract_standard, currency, isPlaybookDirty]);

  // Active Audit Data State per Module
  const [subcontractAudit, setSubcontractAudit] = useState<ConstructionAuditResponse>(
    SUBCONTRACT_PRESETS[0].initialAudit as any
  );
  const [subcontractDocText, setSubcontractDocText] = useState<string>(
    SUBCONTRACT_PRESETS[0].documentText
  );

  const [changeOrderAudit, setChangeOrderAudit] = useState<ConstructionAuditResponse>(
    CHANGE_ORDER_PRESETS[0].initialAudit as any
  );
  const [changeOrderDocText, setChangeOrderDocText] = useState<string>(
    CHANGE_ORDER_PRESETS[0].documentText
  );
  const [changeOrderBaselineSOW, setChangeOrderBaselineSOW] = useState<string>(
    CHANGE_ORDER_PRESETS[0].baselineSowText
  );

  const [coiAudit, setCoiAudit] = useState<ConstructionAuditResponse>(
    COI_PRESETS[0].initialAudit as any
  );
  const [coiDocText, setCoiDocText] = useState<string>(COI_PRESETS[0].documentText);

  const [payAppAudit, setPayAppAudit] = useState<PayAppAuditResult>(PAY_APP_PRESET);
  const [withheldSOVItems, setWithheldSOVItems] = useState<string[]>([]);

  // Async Audit Loading State
  const [isLoadingAudit, setIsLoadingAudit] = useState<boolean>(false);
  const [auditStatusMessage, setAuditStatusMessage] = useState<string | null>(null);
  const [auditError, setAuditError] = useState<{
    message: string;
    canRetry: boolean;
  } | null>(null);

  // Audit History Vault Drawer State
  const [isHistoryDrawerOpen, setIsHistoryDrawerOpen] = useState<boolean>(false);

  // Hidden File Input
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Role permissions helpers
  const isDirector = activeRole === "commercial_director";
  const isQS = activeRole === "quantity_surveyor";
  const isSitePM = activeRole === "site_project_manager";

  // Filter projects by role
  const availableProjects = isDirector
    ? [PORTFOLIO_PROJECT_OPTION, ...PROJECT_OPTIONS]
    : isQS
    ? [PROJECT_OPTIONS[0], PROJECT_OPTIONS[1]]
    : [PROJECT_OPTIONS[1], PROJECT_OPTIONS[3]];

  // Active Findings helper based on current module
  const getCurrentAuditData = (): ConstructionAuditResponse => {
    switch (activeModule) {
      case "subcontract_tender":
        return subcontractAudit;
      case "change_order":
        return changeOrderAudit;
      case "coi_compliance":
        return coiAudit;
      case "pay_application":
        return {
          audit_id: payAppAudit.audit_id,
          doc_type: "pay_application",
          currency: payAppAudit.currency,
          contract_standard: payAppAudit.contract_standard,
          project_reference: selectedProject.name,
          audit_timestamp: new Date().toISOString(),
          overall_risk_score: payAppAudit.overbilling_detected ? 78 : 95,
          risk_grade: payAppAudit.overbilling_detected ? "High Commercial Risk" : "Approved",
          compliance_status: payAppAudit.overbilling_detected
            ? "CONDITIONAL_APPROVAL_REQUIRED"
            : "COMPLIANT",
          executive_summary: payAppAudit.overbilling_detected
            ? `Schedule of Values audit flagged ${payAppAudit.formatted_overbilled_amount || "$25,000"} overbilled on line 05-200. Certified payment recommended after withholding and receipt of executed statutory lien waiver.`
            : "All Schedule of Values line items and cumulative billings conform to contract limits.",
          workflow_metrics: payAppAudit.duckdb_query_metrics,
          findings: [
            ...(payAppAudit.overbilling_detected
              ? [
                  {
                    finding_id: "SOV-OVERBILL-01",
                    category: "OVERBILLING_VARIANCE",
                    severity: "CRITICAL" as const,
                    issue_title: "Line Item 05-200 Exceeds Contract Scheduled Cap",
                    commercial_impact:
                      "Subcontractor billed $375,000 against a $350,000 scheduled cap, creating a 107.1% overbilling of $25,000.",
                    policy_or_threshold_breached:
                      "House Rule Breach: Schedule of Values billing cannot exceed scheduled value without signed Change Order",
                    recommended_action:
                      "Withhold $25,000 overbilling from current certified draw voucher.",
                    suggested_redline:
                      "Deduct line 05-200 excess: certified line payment adjusted from $125,000 to $100,000.",
                    financial_exposure: payAppAudit.overbilled_amount || 25000,
                    accepted: withheldSOVItems.includes("05-200"),
                    requires_director_sign_off: true,
                    director_signed_off: withheldSOVItems.includes("05-200"),
                  },
                ]
              : []),
            ...(payAppAudit.missing_lien_waiver
              ? [
                  {
                    finding_id: "SOV-LIEN-01",
                    category: "MISSING_LIEN_WAIVER",
                    severity: "HIGH" as const,
                    issue_title: "Missing Conditional Partial Statutory Lien Waiver",
                    commercial_impact:
                      "Disbursement without statutory lien waiver risks mechanic's liens from lower-tier suppliers.",
                    policy_or_threshold_breached:
                      "House Rule Breach: Mandatory conditional partial lien waiver required prior to disbursement",
                    recommended_action:
                      "Hold payment check release until signed conditional waiver is delivered.",
                    suggested_redline:
                      "Payment release conditional upon delivery of executed interim statutory lien waiver.",
                    financial_exposure: 15000,
                    accepted: true,
                    requires_director_sign_off: true,
                    director_signed_off: true,
                  },
                ]
              : []),
          ],
          mandatory_action_items: payAppAudit.commercial_recommendations,
        };
    }
  };

  const currentAuditData = getCurrentAuditData();
  const currentFindings = currentAuditData.findings || [];

  // Count pending critical/high items requiring Director sign-off
  const pendingDirectorItems = currentFindings.filter(
    (f) =>
      (f.severity === "CRITICAL" || f.severity === "HIGH" || !!f.requires_director_sign_off) &&
      !f.director_signed_off
  );

  // Maker-Checker: Authorize & Sign Off (Director Only)
  const handleDirectorSignOff = (findingId: string) => {
    if (!isDirector) {
      setAuthNotification("Unauthorized (403): Only Commercial Directors can approve findings.");
      setTimeout(() => setAuthNotification(null), 5000);
      return;
    }

    const logSignOff = (title: string) => {
      const entry: GovernanceAuditEntry = {
        id: `gov-${Date.now()}`,
        timestamp: new Date().toISOString().replace("T", " ").slice(0, 19),
        actor_name: authSession.user?.name || "Seat 01 — Commercial Director",
        actor_role: "commercial_director",
        action_type: "DIRECTOR_SIGN_OFF",
        description: `Authorized & signed off Critical Risk exception: ${title}`,
        project_reference: selectedProject.name,
        severity_level: "APPROVAL",
      };
      setAuditTrail((prev) => [entry, ...prev]);
    };

    const currentAudit = getCurrentAuditData();
    const auditId = currentAudit?.audit_id;

    if (auditId && !auditId.startsWith("SAMPLE-")) {
      fetch(`/api/tenant/audits/${auditId}/signoff`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          verdict: "APPROVED",
          notes: `Commercial Director signed off finding ${findingId}`,
        }),
      })
        .then(async (res) => {
          if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            setAuthNotification(`Sign-off blocked (${res.status}): ${err.detail || "Maker cannot approve own audit."}`);
            setTimeout(() => setAuthNotification(null), 6000);
          } else {
            setAuthNotification(`Sign-off persisted to server governance ledger for audit ${auditId}.`);
            setTimeout(() => setAuthNotification(null), 4000);
          }
        })
        .catch((e) => {
          setAuthNotification(`Sign-off sync failed: ${e.message}`);
          setTimeout(() => setAuthNotification(null), 5000);
        });
    }

    if (activeModule === "subcontract_tender") {
      setSubcontractAudit((prev) => {
        const match = prev.findings.find((f) => f.finding_id === findingId);
        if (match) logSignOff(match.issue_title);
        return {
          ...prev,
          findings: prev.findings.map((f) =>
            f.finding_id === findingId
              ? {
                  ...f,
                  director_signed_off: !f.director_signed_off,
                  accepted: !f.director_signed_off,
                  signed_off_by: "Seat 01 — Commercial Director",
                  signed_off_at: new Date().toISOString(),
                }
              : f
          ),
        };
      });
    } else if (activeModule === "change_order") {
      setChangeOrderAudit((prev) => {
        const match = prev.findings.find((f) => f.finding_id === findingId);
        if (match) logSignOff(match.issue_title);
        return {
          ...prev,
          findings: prev.findings.map((f) =>
            f.finding_id === findingId
              ? {
                  ...f,
                  director_signed_off: !f.director_signed_off,
                  accepted: !f.director_signed_off,
                  signed_off_by: "Seat 01 — Commercial Director",
                  signed_off_at: new Date().toISOString(),
                }
              : f
          ),
        };
      });
    } else if (activeModule === "coi_compliance") {
      setCoiAudit((prev) => {
        const match = prev.findings.find((f) => f.finding_id === findingId);
        if (match) logSignOff(match.issue_title);
        return {
          ...prev,
          findings: prev.findings.map((f) =>
            f.finding_id === findingId
              ? {
                  ...f,
                  director_signed_off: !f.director_signed_off,
                  accepted: !f.director_signed_off,
                  signed_off_by: "Seat 01 — Commercial Director",
                  signed_off_at: new Date().toISOString(),
                }
              : f
          ),
        };
      });
    } else if (activeModule === "pay_application") {
      handleToggleWithholdItem("05-200");
    }
  };

  // Maker-Checker: Escalate to Director (QS / Site PM)
  const handleEscalateToDirector = (findingId: string) => {
    const actorName = isQS
      ? "Seat 03 — Senior Quantity Surveyor"
      : "Seat 04 — Site Project Manager";

    const logEscalation = (title: string) => {
      const entry: GovernanceAuditEntry = {
        id: `gov-${Date.now()}`,
        timestamp: new Date().toISOString().replace("T", " ").slice(0, 19),
        actor_name: actorName,
        actor_role: activeRole,
        action_type: "VARIATION_ESCALATED",
        description: `Escalated ${findingId} to Commercial Director for threshold sign-off: ${title}`,
        project_reference: selectedProject.name,
        severity_level: "CRITICAL",
      };
      setAuditTrail((prev) => [entry, ...prev]);
    };

    const updateFinding = (f: AuditFinding) =>
      f.finding_id === findingId
        ? {
            ...f,
            escalated_at: new Date().toISOString(),
            escalated_by: actorName,
          }
        : f;

    if (activeModule === "subcontract_tender") {
      setSubcontractAudit((prev) => {
        const match = prev.findings.find((f) => f.finding_id === findingId);
        if (match) logEscalation(match.issue_title);
        return { ...prev, findings: prev.findings.map(updateFinding) };
      });
    } else if (activeModule === "change_order") {
      setChangeOrderAudit((prev) => {
        const match = prev.findings.find((f) => f.finding_id === findingId);
        if (match) logEscalation(match.issue_title);
        return { ...prev, findings: prev.findings.map(updateFinding) };
      });
    } else if (activeModule === "coi_compliance") {
      setCoiAudit((prev) => {
        const match = prev.findings.find((f) => f.finding_id === findingId);
        if (match) logEscalation(match.issue_title);
        return { ...prev, findings: prev.findings.map(updateFinding) };
      });
    }
  };

  // Standard Toggle "Approve Amendment" (for non-gated items)
  const handleToggleRedline = (findingId: string) => {
    if (isSitePM) return;

    if (activeModule === "subcontract_tender") {
      setSubcontractAudit((prev) => ({
        ...prev,
        findings: prev.findings.map((f) =>
          f.finding_id === findingId ? { ...f, accepted: !f.accepted } : f
        ),
      }));
    } else if (activeModule === "change_order") {
      setChangeOrderAudit((prev) => ({
        ...prev,
        findings: prev.findings.map((f) =>
          f.finding_id === findingId ? { ...f, accepted: !f.accepted } : f
        ),
      }));
    } else if (activeModule === "coi_compliance") {
      setCoiAudit((prev) => ({
        ...prev,
        findings: prev.findings.map((f) =>
          f.finding_id === findingId ? { ...f, accepted: !f.accepted } : f
        ),
      }));
    } else if (activeModule === "pay_application") {
      handleToggleWithholdItem("05-200");
    }
  };

  // Toggle SOV Withholding
  const handleToggleWithholdItem = (itemNumber: string) => {
    setWithheldSOVItems((prev) =>
      prev.includes(itemNumber)
        ? prev.filter((id) => id !== itemNumber)
        : [...prev, itemNumber]
    );
  };

  // Clear demo data / reset to blank dropzone
  const handleClearAudit = () => {
    setIsSamplePresetMode(false);
    setIsAuditCleared(true);
    setAuditError(null);

    if (activeModule === "subcontract_tender") {
      setSubcontractAudit({
        audit_id: `AUDIT-CLEARED-${Date.now()}`,
        doc_type: "subcontract_tender",
        currency: currency,
        contract_standard: selectedProject.contract_standard,
        project_reference: selectedProject.name,
        audit_timestamp: new Date().toISOString(),
        overall_risk_score: 0,
        risk_grade: "LOW_RISK (A)",
        compliance_status: "COMPLIANT",
        executive_summary: "Audit queue cleared. Upload a commercial subcontract or tender document to begin risk analysis.",
        workflow_metrics: {},
        findings: [],
        mandatory_action_items: [],
      });
      setSubcontractDocText("");
    } else if (activeModule === "change_order") {
      setChangeOrderAudit({
        audit_id: `AUDIT-CLEARED-${Date.now()}`,
        doc_type: "change_order",
        currency: currency,
        contract_standard: selectedProject.contract_standard,
        project_reference: selectedProject.name,
        audit_timestamp: new Date().toISOString(),
        overall_risk_score: 0,
        risk_grade: "LOW_RISK (A)",
        compliance_status: "COMPLIANT",
        executive_summary: "Audit queue cleared. Upload a draft change order or RFI to evaluate against baseline scope.",
        workflow_metrics: {},
        findings: [],
        mandatory_action_items: [],
      });
      setChangeOrderDocText("");
    } else if (activeModule === "coi_compliance") {
      setCoiAudit({
        audit_id: `AUDIT-CLEARED-${Date.now()}`,
        doc_type: "coi_compliance",
        currency: currency,
        contract_standard: selectedProject.contract_standard,
        project_reference: selectedProject.name,
        audit_timestamp: new Date().toISOString(),
        overall_risk_score: 0,
        risk_grade: "LOW_RISK (A)",
        compliance_status: "COMPLIANT",
        site_clearance_verdict: "Cleared for Site",
        executive_summary: "Audit queue cleared. Upload an ACORD 25 Certificate of Insurance to verify compliance.",
        workflow_metrics: {},
        findings: [],
        mandatory_action_items: [],
      });
      setCoiDocText("");
    } else if (activeModule === "pay_application") {
      setPayAppAudit({
        audit_id: `AUDIT-PAYAPP-CLEARED-${Date.now()}`,
        project_name: selectedProject.name,
        currency: currency,
        contract_standard: selectedProject.contract_standard,
        application_number: 1,
        period_ending: new Date().toISOString().slice(0, 10),
        contract_sum: 0,
        formatted_contract_sum: formatCurrencyValue(0, currency),
        total_scheduled_value: 0,
        formatted_total_scheduled_value: formatCurrencyValue(0, currency),
        total_previous_billed: 0,
        total_current_billed: 0,
        formatted_total_current_billed: formatCurrencyValue(0, currency),
        total_materials_stored: 0,
        total_billed_to_date: 0,
        formatted_total_billed_to_date: formatCurrencyValue(0, currency),
        percent_complete: 0,
        retention_rate_pct: 10,
        current_retention_withheld: 0,
        formatted_current_retention_withheld: formatCurrencyValue(0, currency),
        total_retention_withheld: 0,
        net_payment_recommended: 0,
        formatted_net_payment_recommended: formatCurrencyValue(0, currency),
        overbilling_detected: false,
        overbilled_amount: 0,
        formatted_overbilled_amount: formatCurrencyValue(0, currency),
        missing_lien_waiver: false,
        compliance_status: "APPROVED_FOR_PAYMENT",
        duckdb_query_metrics: {},
        line_item_variances: [],
        audit_flags: [],
        commercial_recommendations: [],
      });
      setWithheldSOVItems([]);
    }
  };

  // Preset Selection Handlers
  const handleSelectPreset = (preset: any) => {
    setIsSamplePresetMode(true);
    setIsAuditCleared(false);
    setAuditError(null);

    if (activeModule === "subcontract_tender") {
      setSubcontractAudit(preset.initialAudit);
      setSubcontractDocText(preset.documentText);
      setCurrency(preset.currency as CurrencyCode);
    } else if (activeModule === "change_order") {
      setChangeOrderAudit(preset.initialAudit);
      setChangeOrderDocText(preset.documentText);
      setChangeOrderBaselineSOW(preset.baselineSowText);
      setCurrency(preset.currency as CurrencyCode);
    } else if (activeModule === "coi_compliance") {
      setCoiAudit(preset.initialAudit);
      setCoiDocText(preset.documentText);
      setCurrency(preset.currency as CurrencyCode);
    }
  };

  // Run Backend Audit API
  const handleExecuteAudit = async (docTextToAudit?: string) => {
    setIsLoadingAudit(true);
    setIsSamplePresetMode(false);
    setIsAuditCleared(false);
    setAuditError(null);
    setAuditStatusMessage("Verifying commercial contract terms & rule compliance...");

    const textToAnalyze =
      docTextToAudit ||
      (activeModule === "subcontract_tender"
        ? subcontractDocText
        : activeModule === "change_order"
        ? changeOrderDocText
        : activeModule === "coi_compliance"
        ? coiDocText
        : "");

    try {
      if (activeModule === "pay_application") {
        const res = await fetch("/api/audit/pay-app", {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            project_name: selectedProject.name,
            currency: currency,
            contract_standard: selectedProject.contract_standard,
            contractor_name: "Main Contractor LLC",
            subcontractor_name: "Trade Subcontractor Corp",
            application_number: 6,
            period_ending: "2026-10-31",
            contract_sum: payAppAudit.contract_sum,
            retention_rate_pct: playbookSettings.standard_retention_pct,
            lien_waiver_submitted: !payAppAudit.missing_lien_waiver,
            lien_waiver_type: "CONDITIONAL_PARTIAL",
            sov_line_items: payAppAudit.line_item_variances,
          }),
        });

        if (res.ok) {
          const data = await res.json();
          setPayAppAudit(data);
          setAuditStatusMessage("Pay App Schedule audit verified.");
        } else {
          const errData = await res.json().catch(() => ({}));
          const errMsg =
            errData.detail || `Pay Application audit failed (HTTP ${res.status}).`;
          setAuditError({ message: errMsg, canRetry: true });
        }
      } else {
        const res = await fetch("/api/audit/construction", {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            doc_type: activeModule,
            currency: currency,
            contract_standard: selectedProject.contract_standard,
            document_text: textToAnalyze,
            baseline_scope_text: activeModule === "change_order" ? changeOrderBaselineSOW : undefined,
            project_reference: selectedProject.name,
            playbook_thresholds: {
              max_liquidated_damages_cap_pct: playbookSettings.max_liquidated_damages_cap_pct,
              allow_pay_if_paid: playbookSettings.allow_pay_if_paid,
              standard_overhead_markup_pct: playbookSettings.standard_overhead_markup_pct,
              standard_profit_markup_pct: playbookSettings.standard_profit_markup_pct,
              min_general_liability_per_occurrence: playbookSettings.min_general_liability_per_occurrence,
              min_umbrella_liability: playbookSettings.min_umbrella_liability,
              standard_retention_pct: playbookSettings.standard_retention_pct,
              notice_window_days: playbookSettings.notice_window_days,
            },
          }),
        });

        if (res.ok) {
          const data: ConstructionAuditResponse = await res.json();
          if (activeModule === "subcontract_tender") setSubcontractAudit(data);
          else if (activeModule === "change_order") setChangeOrderAudit(data);
          else if (activeModule === "coi_compliance") setCoiAudit(data);
          setAuditStatusMessage("Commercial audit verified.");
        } else {
          const errData = await res.json().catch(() => ({}));
          const errMsg =
            errData.detail || `Commercial contract audit failed (HTTP ${res.status}).`;
          setAuditError({ message: errMsg, canRetry: true });
        }
      }
    } catch (err: any) {
      setAuditError({
        message: err.message || "Network error while connecting to commercial audit service.",
        canRetry: true,
      });
    } finally {
      setIsLoadingAudit(false);
      setTimeout(() => setAuditStatusMessage(null), 3000);
    }
  };

  // Load Past Audit from Vault History Drawer
  const handleLoadAuditFromHistory = (loadedAudit: ConstructionAuditResponse) => {
    setIsSamplePresetMode(false);
    setIsAuditCleared(false);
    setAuditError(null);

    const docType = loadedAudit.doc_type as WorkflowModule;
    if (
      docType &&
      ["subcontract_tender", "change_order", "coi_compliance", "pay_application"].includes(docType)
    ) {
      setActiveModule(docType);
    }

    if (docType === "subcontract_tender") {
      setSubcontractAudit(loadedAudit);
    } else if (docType === "change_order") {
      setChangeOrderAudit(loadedAudit);
    } else if (docType === "coi_compliance") {
      setCoiAudit(loadedAudit);
    } else if (docType === "pay_application") {
      setPayAppAudit((prev) => ({
        ...prev,
        audit_id: loadedAudit.audit_id,
        project_name: loadedAudit.project_reference,
        currency: (loadedAudit.currency as CurrencyCode) || prev.currency,
        contract_standard: loadedAudit.contract_standard || prev.contract_standard,
      }));
    }

    if (loadedAudit.currency && CURRENCY_LIST.some((c) => c.code === loadedAudit.currency)) {
      setCurrency(loadedAudit.currency as CurrencyCode);
    }

    const matchingProject = availableProjects.find(
      (p) =>
        p.name === loadedAudit.project_reference ||
        p.contract_standard === loadedAudit.contract_standard
    );
    if (matchingProject) {
      setSelectedProject(matchingProject);
    }

    setAuthNotification(`Loaded audit record ${loadedAudit.audit_id} for ${loadedAudit.project_reference}.`);
    setTimeout(() => setAuthNotification(null), 4000);
  };

  const processUploadedFile = async (file: File) => {
    const validation = validateUploadFile(file);
    if (!validation.allowed) {
      setAuthNotification(validation.errorMessage || PDF_DOCX_BLOCKED_MESSAGE);
      return;
    }

    try {
      const content = await readTextFileAsync(file);
      if (!content.trim()) {
        setAuthNotification("Uploaded file is empty. Please upload a TXT file containing contract terms.");
        return;
      }

      if (activeModule === "pay_application") {
        const parsedItems = parseSOVFromDelimitedText(content);
        if (parsedItems && parsedItems.length > 0) {
          const totalSched = parsedItems.reduce((s, it) => s + (it.scheduled_value || 0), 0);
          const totalCur = parsedItems.reduce((s, it) => s + (it.current_billed || 0), 0);
          const totalPrev = parsedItems.reduce((s, it) => s + (it.previous_billed || 0), 0);
          const totalBilled = parsedItems.reduce(
            (s, it) => s + (it.total_billed_to_date || (it.previous_billed + it.current_billed) || 0),
            0
          );
          const totalOver = parsedItems.reduce((s, it) => s + (it.overbilled_amount || 0), 0);

          setPayAppAudit((prev) => ({
            ...prev,
            contract_sum: totalSched,
            formatted_contract_sum: formatCurrencyValue(totalSched, currency),
            total_scheduled_value: totalSched,
            formatted_total_scheduled_value: formatCurrencyValue(totalSched, currency),
            total_previous_billed: totalPrev,
            total_current_billed: totalCur,
            formatted_total_current_billed: formatCurrencyValue(totalCur, currency),
            total_billed_to_date: totalBilled,
            formatted_total_billed_to_date: formatCurrencyValue(totalBilled, currency),
            overbilling_detected: totalOver > 0,
            overbilled_amount: totalOver,
            formatted_overbilled_amount: formatCurrencyValue(totalOver, currency),
            line_item_variances: parsedItems,
          }));
          setIsSamplePresetMode(false);
          setIsAuditCleared(false);
          setAuthNotification(`Imported ${parsedItems.length} Schedule of Values line items.`);
        } else {
          setAuthNotification(
            "Pay Application audit requires Schedule of Values line items. Upload a CSV/TXT with columns: Item, Description, Scheduled Value, Previous Billed, Current Draw; or select the AIA G702/G703 preset."
          );
          return;
        }
      } else if (activeModule === "subcontract_tender") {
        setSubcontractDocText(content);
        handleExecuteAudit(content);
      } else if (activeModule === "change_order") {
        setChangeOrderDocText(content);
        handleExecuteAudit(content);
      } else if (activeModule === "coi_compliance") {
        setCoiDocText(content);
        handleExecuteAudit(content);
      }
    } catch (err: any) {
      setAuthNotification(`File processing error: ${err.message || "Failed to read file."}`);
    }
  };

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    processUploadedFile(file);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (!isDragOver) setIsDragOver(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) {
      processUploadedFile(file);
    }
  };

  const handleSavePlaybook = async (newSettings: PlaybookSettings) => {
    if (!isDirector) {
      setAuthNotification("Unauthorized (403): Playbook edits restricted to Commercial Director.");
      setTimeout(() => setAuthNotification(null), 5000);
      return;
    }
    setPlaybookSettings(newSettings);
    setIsPlaybookDirty(false);

    try {
      const res = await fetch("/api/construction/playbooks", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          contract_standard: selectedProject.contract_standard,
          thresholds: newSettings,
          change_summary: `Director adjusted ${selectedProject.contract_standard} thresholds (LD Cap: ${newSettings.max_liquidated_damages_cap_pct}%, OH: ${newSettings.standard_overhead_markup_pct}%)`,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        setPlaybookVersion(data.version || 1);
        setAuthNotification(`Playbook v${data.version || 1} persisted to server governance ledger.`);
        setTimeout(() => setAuthNotification(null), 4000);
      } else {
        const err = await res.json().catch(() => ({}));
        setAuthNotification(`Playbook update blocked (${res.status}): ${err.detail || "Forbidden"}`);
        setTimeout(() => setAuthNotification(null), 6000);
      }
    } catch (e: any) {
      setAuthNotification(`Playbook server sync failed: ${e.message}`);
      setTimeout(() => setAuthNotification(null), 5000);
    }

    setAuditTrail((prev) => [
      {
        id: `gov-${Date.now()}`,
        timestamp: new Date().toISOString().replace("T", " ").slice(0, 19),
        actor_name: authSession.user?.name || "Seat 01 — Commercial Director",
        actor_role: "commercial_director",
        action_type: "PLAYBOOK_EDIT",
        description: `Updated Company Playbook thresholds (LD Cap: ${newSettings.max_liquidated_damages_cap_pct}%, OH: ${newSettings.standard_overhead_markup_pct}%)`,
        project_reference: selectedProject.name,
        severity_level: "INFO",
      },
      ...prev,
    ]);
    handleExecuteAudit();
  };

  const handleRollbackPlaybook = async (targetVersion: number) => {
    if (!isDirector) {
      setAuthNotification("Unauthorized (403): Playbook rollback restricted to Commercial Director.");
      setTimeout(() => setAuthNotification(null), 5000);
      return;
    }
    try {
      const res = await fetch(
        `/api/construction/playbooks/${selectedProject.contract_standard}/rollback/${targetVersion}`,
        {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
        }
      );
      if (res.ok) {
        const data = await res.json();
        const rolledVersion = data.version ?? data.active_version ?? targetVersion;
        setPlaybookVersion(rolledVersion);
        setIsPlaybookDirty(false);
        if (data.thresholds) {
          setPlaybookSettings((prev) => ({ ...prev, ...data.thresholds }));
        }
        setAuthNotification(`Playbook successfully rolled back to v${rolledVersion}.`);
        setTimeout(() => setAuthNotification(null), 4000);
        setAuditTrail((prev) => [
          {
            id: `gov-${Date.now()}`,
            timestamp: new Date().toISOString().replace("T", " ").slice(0, 19),
            actor_name: authSession.user?.name || "Seat 01 — Commercial Director",
            actor_role: "commercial_director",
            action_type: "PLAYBOOK_EDIT",
            description: `Rolled back ${selectedProject.contract_standard} Playbook to v${rolledVersion}`,
            project_reference: selectedProject.name,
            severity_level: "INFO",
          },
          ...prev,
        ]);
        handleExecuteAudit();
      } else {
        const err = await res.json().catch(() => ({}));
        setAuthNotification(`Rollback blocked (${res.status}): ${err.detail || "Forbidden"}`);
        setTimeout(() => setAuthNotification(null), 6000);
      }
    } catch (e: any) {
      setAuthNotification(`Rollback failed: ${e.message}`);
      setTimeout(() => setAuthNotification(null), 5000);
    }
  };

  // Team drawer operations
  const handleAddTeamMember = (newM: Omit<TeamMember, "id" | "date_added" | "status">) => {
    const created: TeamMember = {
      ...newM,
      id: `user-${Date.now()}`,
      date_added: new Date().toISOString().slice(0, 10),
      status: "ACTIVE",
    };
    setTeamMembers((prev) => [...prev, created]);
    setAuditTrail((prev) => [
      {
        id: `gov-${Date.now()}`,
        timestamp: new Date().toISOString().replace("T", " ").slice(0, 19),
        actor_name: "Seat 01 — Commercial Director",
        actor_role: "commercial_director",
        action_type: "ACCESS_GRANTED",
        description: `Issued security clearance to ${newM.name} (${newM.role.replace(/_/g, " ")}) for ${newM.project_scope}`,
        severity_level: "INFO",
      },
      ...prev,
    ]);
  };

  const handleUpdateRole = (id: string, newRole: UserRole) => {
    const member = teamMembers.find((m) => m.id === id);
    setTeamMembers((prev) =>
      prev.map((m) => (m.id === id ? { ...m, role: newRole } : m))
    );
    if (member) {
      setAuditTrail((prev) => [
        {
          id: `gov-${Date.now()}`,
          timestamp: new Date().toISOString().replace("T", " ").slice(0, 19),
          actor_name: "Seat 01 — Commercial Director",
          actor_role: "commercial_director",
          action_type: "ROLE_CHANGED",
          description: `Updated security role for ${member.name} to ${newRole.replace(/_/g, " ")}`,
          severity_level: "INFO",
        },
        ...prev,
      ]);
    }
  };

  const handleRevokeMember = (id: string) => {
    const member = teamMembers.find((m) => m.id === id);
    setTeamMembers((prev) => prev.filter((m) => m.id !== id));
    if (member) {
      setAuditTrail((prev) => [
        {
          id: `gov-${Date.now()}`,
          timestamp: new Date().toISOString().replace("T", " ").slice(0, 19),
          actor_name: "Seat 01 — Commercial Director",
          actor_role: "commercial_director",
          action_type: "ACCESS_REVOKED",
          description: `Revoked security credentials and site clearance for ${member.name}`,
          severity_level: "CRITICAL",
        },
        ...prev,
      ]);
    }
  };

  // Compute Live Telemetry KPIs
  const totalAcceptedCount = currentFindings.filter(
    (f) => f.accepted || f.director_signed_off
  ).length;
  const activeUnacceptedFindings = currentFindings.filter(
    (f) => !f.accepted && !f.director_signed_off
  );
  const criticalCount = activeUnacceptedFindings.filter((f) => f.severity === "CRITICAL").length;
  const highCount = activeUnacceptedFindings.filter((f) => f.severity === "HIGH").length;

  const totalProtectedExposure =
    currentFindings
      .filter((f) => f.accepted || f.director_signed_off)
      .reduce((sum, f) => sum + (f.financial_exposure || 0), 0) +
    (activeModule === "pay_application" && withheldSOVItems.includes("05-200")
      ? payAppAudit.overbilled_amount || 25000
      : 0);

  const activeDocText =
    activeModule === "subcontract_tender"
      ? subcontractDocText
      : activeModule === "change_order"
      ? changeOrderDocText
      : activeModule === "coi_compliance"
      ? coiDocText
      : "";

  const hasFindingsOrText =
    currentFindings.length > 0 || Boolean(activeDocText && activeDocText.trim().length > 0);

  const dynamicTelemetry = calculateDynamicHoursSaved(
    currentFindings.length,
    activeDocText ? activeDocText.length : 0,
    isAuditCleared
  );

  const honestCompliance = formatHonestComplianceRating(
    currentAuditData.overall_risk_score,
    isAuditCleared,
    hasFindingsOrText
  );

  return (
    <div className="min-h-screen bg-alabaster text-[#1E2022] font-sans flex flex-col">
      {/* =========================================================================
          1. TOP NAVIGATION HEADER (DEEP ARCHITECTURAL CHARCOAL SINGLE ROW - NO WRAP)
      ========================================================================= */}
      <header className="sticky top-0 z-40 bg-[#1E2022] border-b border-[#2C2E30] text-[#F7F5F2] shadow-md px-3 sm:px-4 py-2">
        <div className="max-w-[1600px] mx-auto flex items-center justify-between gap-2 overflow-x-auto whitespace-nowrap scrollbar-none">
          {/* Left: Logo & Project Selector */}
          <div className="flex items-center gap-2.5 shrink-0">
            <ClauseGuardLogo size="md" variant="dark" showSubtitle={false} />

            <div className="h-4 w-px bg-[#323538]" />

            {/* Active Project Pill */}
            <div className="flex items-center gap-1.5 bg-[#282A2D] border border-[#3A3D40] rounded-md px-2 py-1 text-xs">
              <span className="text-[10px] font-mono uppercase text-[#A09D98] font-semibold shrink-0">
                Project:
              </span>
              <select
                value={selectedProject.id}
                onChange={(e) => {
                  const found = availableProjects.find((p) => p.id === e.target.value);
                  if (found) {
                    setSelectedProject(found);
                    setCurrency(found.default_currency);
                  }
                }}
                className="bg-transparent font-semibold text-[#F7F5F2] focus:outline-none cursor-pointer pr-1 max-w-[190px] truncate"
                title={selectedProject.name}
              >
                {availableProjects.map((proj) => (
                  <option key={proj.id} value={proj.id} className="bg-[#1E2022] text-[#F7F5F2]">
                    {proj.name} ({proj.contract_standard})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Right: Controls & RBAC Actions */}
          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            {/* Server-Side Session / Demo Auth Badge */}
            {authSession.isAuthenticated && authSession.isDemoAuth ? (
              <div
                className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-amber-950/80 border border-amber-500/70 text-amber-300 text-xs font-mono font-bold shadow-sm"
                title="Demo Auth Mode: Server-signed HMAC session active via secure cookie. In production, enterprise IdP / SSO (e.g. Clerk / Auth0) provides authenticated identity."
              >
                <span className="w-2 h-2 rounded-full bg-amber-400 animate-pulse" />
                <span>DEMO AUTH MODE</span>
              </div>
            ) : (
              <div
                className="flex items-center gap-1.5 px-2 py-1 rounded-md bg-[#282A2D] border border-[#3A3D40] text-[#A09D98] text-xs font-mono"
                title="Production IdP / SSO authentication required. Gated demo auth disabled."
              >
                <span className="w-1.5 h-1.5 rounded-full bg-stone-500" />
                <span className="text-[10px] uppercase font-semibold">IdP Required</span>
              </div>
            )}

            {/* Active Role Selector Pill */}
            <div className="flex items-center gap-1.5 bg-[#282A2D] border border-[#3A3D40] rounded-md px-2 py-1 text-xs">
              <span className="text-[10px] font-mono uppercase text-[#DFB13B] font-semibold shrink-0">
                Role:
              </span>
              <select
                value={activeRole}
                onChange={(e) => handleRoleSwitch(e.target.value as UserRole)}
                className="bg-transparent font-bold text-[#F7F5F2] focus:outline-none cursor-pointer pr-1 max-w-[175px] truncate"
                title="Switch role to test live permission boundaries"
              >
                <option value="commercial_director" className="bg-[#1E2022] text-[#F7F5F2]">
                  Commercial Director (Admin)
                </option>
                <option value="quantity_surveyor" className="bg-[#1E2022] text-[#F7F5F2]">
                  Quantity Surveyor / Estimator
                </option>
                <option value="site_project_manager" className="bg-[#1E2022] text-[#F7F5F2]">
                  Site Project Manager
                </option>
              </select>
            </div>

            {/* Multi-Currency Selector */}
            <div className="flex items-center gap-1 bg-[#282A2D] border border-[#3A3D40] rounded-md px-1.5 py-1 text-xs font-mono">
              <span className="text-[10px] text-[#A09D98] uppercase font-semibold">
                Curr:
              </span>
              <select
                value={currency}
                onChange={(e) => setCurrency(e.target.value as CurrencyCode)}
                className="bg-transparent font-bold text-[#F7F5F2] focus:outline-none cursor-pointer"
              >
                {CURRENCY_LIST.map((c) => (
                  <option key={c.code} value={c.code} className="bg-[#1E2022] text-[#F7F5F2]">
                    {c.code}
                  </option>
                ))}
              </select>
            </div>

            {/* Hidden File Input */}
            <input
              type="file"
              ref={fileInputRef}
              onChange={handleFileUpload}
              accept=".pdf,.docx,.txt"
              className="hidden"
            />

            {/* Upload Document Button */}
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="px-2.5 py-1.5 rounded-md border border-[#3A3D40] bg-[#282A2D] hover:bg-[#34373B] text-xs font-mono font-semibold text-[#F7F5F2] flex items-center gap-1.5 transition-all shadow-sm whitespace-nowrap"
              title={isSitePM ? "Upload COI / Quote" : "Upload Contract"}
            >
              <Upload className="w-3.5 h-3.5 text-[#DFB13B]" />
              <span>Upload</span>
            </button>

            {/* Export Audit PDF Button */}
            <button
              type="button"
              onClick={() => setIsExportModalOpen(true)}
              className="px-2.5 py-1.5 rounded-md border border-[#3A3D40] bg-[#282A2D] hover:bg-[#34373B] text-xs font-mono font-semibold text-[#F7F5F2] flex items-center gap-1.5 transition-all shadow-sm whitespace-nowrap"
              title="Export Audit PDF"
            >
              <FileDown className="w-3.5 h-3.5 text-[#DFB13B]" />
              <span>Export PDF</span>
            </button>

            {/* Audit History Vault Trigger */}
            <button
              type="button"
              onClick={() => setIsHistoryDrawerOpen(true)}
              className="px-2.5 py-1.5 rounded-md border border-[#3A3D40] bg-[#282A2D] hover:bg-[#34373B] text-xs font-mono font-semibold text-[#F7F5F2] flex items-center gap-1.5 transition-all shadow-sm whitespace-nowrap"
              title="Audit History & Saved Documents Vault"
            >
              <FolderArchive className="w-3.5 h-3.5 text-[#DFB13B]" />
              <span>Audit History</span>
            </button>

            {/* Team & Access Drawer Button */}
            <button
              type="button"
              onClick={() => setIsTeamDrawerOpen(true)}
              className="px-2.5 py-1.5 rounded-md border border-[#3A3D40] bg-[#282A2D] hover:bg-[#34373B] text-xs font-mono font-semibold text-[#F7F5F2] flex items-center gap-1.5 transition-all shadow-sm whitespace-nowrap"
              title="Team & Access Governance"
            >
              <Users className="w-3.5 h-3.5 text-[#DFB13B]" />
              <span>Team & Access</span>
            </button>

            {/* Company Playbook Trigger */}
            <button
              type="button"
              onClick={() => setIsPlaybookOpen(true)}
              className="px-2.5 py-1.5 rounded-md border border-[#DFB13B]/60 bg-[#2A251D] hover:bg-[#383024] text-xs font-mono font-bold text-[#F7F5F2] flex items-center gap-1.5 transition-all shadow-sm whitespace-nowrap"
              title="Company Playbook Settings"
            >
              <Sliders className="w-3.5 h-3.5 text-[#DFB13B]" />
              <span>Playbook</span>
              <span className="text-[9px] bg-[#DFB13B] text-[#1E2022] px-1 py-0.2 rounded font-mono font-extrabold">
                PRO
              </span>
            </button>
          </div>
        </div>
      </header>

      {/* Real-time Governance / Auth Notice Banner */}
      {authNotification && (
        <div className="bg-amber-950/90 border-b border-amber-600 px-4 py-2 text-xs font-mono text-amber-200 flex items-center justify-between shadow-sm animate-fade-in">
          <span className="font-semibold">{authNotification}</span>
          <button
            type="button"
            onClick={() => setAuthNotification(null)}
            className="text-amber-300 hover:text-white font-bold ml-2 text-sm leading-none"
          >
            ✕
          </button>
        </div>
      )}

      {/* Main Container */}
      <main
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={`flex-1 max-w-[1600px] w-full mx-auto p-3.5 sm:p-5 space-y-3.5 transition-all ${
          isDragOver ? "ring-2 ring-[#C69320] bg-[#FCF6E3]/20 rounded-xl" : ""
        }`}
      >
        {/* Drag-and-Drop Active Banner */}
        {isDragOver && (
          <div className="p-3 bg-[#FCF6E3] border-2 border-dashed border-[#C69320] rounded-lg text-center text-xs font-mono font-bold text-[#8C6510] animate-pulse">
            Drop TXT / SOV schedule file here to scan and evaluate
          </div>
        )}
        {/* =========================================================================
            2. COMPACT SLEEK HORIZONTAL TELEMETRY BAR (MAX-H-[104PX])
        ========================================================================= */}
        <div className="bg-white border border-[#E4DFD8] rounded-lg shadow-sm flex flex-col lg:flex-row items-stretch divide-y lg:divide-y-0 lg:divide-x divide-[#E4DFD8] lg:max-h-[104px] overflow-hidden">
          {/* 4 Compact Metric Cells */}
          <div className="grid grid-cols-2 sm:grid-cols-4 flex-1 divide-x divide-stone-100">
            {/* 1. Margin Protected (Prominent Brushed Metallic Gold Accent) */}
            <div className="p-3 sm:p-3.5 flex flex-col justify-between border-l-4 border-l-[#C69320] bg-[#FCF6E3]/40">
              <span className="text-[10px] font-mono uppercase text-stone-500 font-semibold tracking-wider flex items-center justify-between">
                <span>Margin Protected</span>
                <span className="w-1.5 h-1.5 rounded-full bg-[#C69320]" />
              </span>
              <div className="text-xl sm:text-2xl font-bold font-mono text-[#2E7D5B] tracking-tight tabular-nums mt-0.5">
                {isSitePM
                  ? "Clearance Required"
                  : formatCurrencyValue(totalProtectedExposure, currency)}
              </div>
              <span className="text-[10px] text-[#8C6510] font-mono mt-0.5 font-semibold">
                {isSitePM
                  ? "Director / QS Clearance Required"
                  : `${totalAcceptedCount} Amendments Approved`}
              </span>
            </div>

            {/* 2. Flagged Provisions */}
            <div className="p-3 sm:p-3.5 flex flex-col justify-between">
              <span className="text-[10px] font-mono uppercase text-stone-500 font-semibold tracking-wider">
                Flagged Provisions
              </span>
              <div className="text-xl sm:text-2xl font-bold font-mono text-[#C83E3B] tracking-tight tabular-nums mt-0.5">
                {activeUnacceptedFindings.length} Items
              </div>
              <span className="text-[10px] text-stone-400 font-mono mt-0.5">
                {criticalCount} Critical • {highCount} High
              </span>
            </div>

            {/* 3. Compliance Rating */}
            <div className="p-3 sm:p-3.5 flex flex-col justify-between">
              <span className="text-[10px] font-mono uppercase text-stone-500 font-semibold tracking-wider">
                Compliance Rating
              </span>
              <div
                className={`text-xl sm:text-2xl font-bold font-mono tracking-tight tabular-nums mt-0.5 ${honestCompliance.badgeStyle}`}
              >
                {honestCompliance.scoreText}
              </div>
              <span className="text-[10px] text-stone-500 font-mono mt-0.5 font-medium">
                {honestCompliance.statusText}
              </span>
            </div>

            {/* 4. Estimator Hours Saved */}
            <div className="p-3 sm:p-3.5 flex flex-col justify-between">
              <span className="text-[10px] font-mono uppercase text-stone-500 font-semibold tracking-wider">
                Estimator Hours Saved
              </span>
              <div className="text-xl sm:text-2xl font-bold font-mono text-[#1E2022] tracking-tight tabular-nums mt-0.5">
                {dynamicTelemetry.hoursSavedText}
              </div>
              <span className="text-[10px] text-stone-400 font-mono mt-0.5">
                {dynamicTelemetry.subtext}
              </span>
            </div>
          </div>

          {/* Compact Inline 3×3 Exposure Grid on the right */}
          <div className="w-full lg:w-[270px] p-2 bg-stone-50/50 flex flex-col justify-center shrink-0">
            <RiskMatrix3x3
              findings={currentFindings}
              currency={currency}
            />
          </div>
        </div>

        {/* Persistent Inline Commercial Audit Error Alert */}
        {auditError && (
          <div className="p-3 rounded-lg bg-crimson-50 border border-crimson-200 text-xs font-mono text-crimson-900 flex items-center justify-between shadow-xs">
            <div className="flex items-center gap-2">
              <AlertCircle className="w-4 h-4 text-crimson-700 shrink-0" />
              <div>
                <span className="font-bold">Commercial Audit Failed: </span>
                <span>{auditError.message}</span>
              </div>
            </div>
            <div className="flex items-center gap-2">
              {auditError.canRetry && (
                <button
                  type="button"
                  onClick={() => handleExecuteAudit()}
                  className="px-2.5 py-1 rounded bg-crimson-700 hover:bg-crimson-800 text-white font-mono text-[11px] font-bold flex items-center gap-1 transition-all"
                >
                  <RefreshCw className="w-3 h-3 text-white" />
                  <span>Retry Audit</span>
                </button>
              )}
              <button
                type="button"
                onClick={() => setAuditError(null)}
                className="text-crimson-700 hover:text-crimson-900 font-bold px-1.5 py-0.5 text-sm leading-none rounded hover:bg-crimson-100 transition-colors"
                title="Dismiss error"
              >
                ✕
              </button>
            </div>
          </div>
        )}

        {/* Audit Status / Running Notification */}
        {auditStatusMessage && (
          <div className="p-2 rounded-md bg-stone-100 border border-stone-200 text-xs font-mono text-[#1E2022] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <RefreshCw className="w-3.5 h-3.5 text-[#1E2022] animate-spin" />
              <span>{auditStatusMessage}</span>
            </div>
          </div>
        )}

        {/* =========================================================================
            3. 4-MODULE WORKFLOW SWITCHER & PRESET SELECTION STRIP (GOLD PROMINENCE)
        ========================================================================= */}
        <div className="bg-white border border-[#E4DFD8] rounded-lg p-2 shadow-sm space-y-2">
          {/* Main 4 Segmented Tabs */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-1.5 p-1 bg-stone-100/70 rounded-md">
            {(
              [
                {
                  id: "subcontract_tender",
                  title: "Pre-Bid & Subcontracts",
                  sub: "Pay-when-paid, LDs & scope",
                },
                {
                  id: "change_order",
                  title: "Change Orders & Variations",
                  sub: "Baseline SOW & markup rules",
                },
                {
                  id: "coi_compliance",
                  title: "COI & Insurance Compliance",
                  sub: "ACORD 25 & site clearance",
                },
                {
                  id: "pay_application",
                  title: "Pay Apps & Draw Releases",
                  sub: "AIA G702, retainage & SOV",
                },
              ] as const
            ).map((tab) => {
              const isActive = activeModule === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => {
                    setActiveModule(tab.id);
                  }}
                  className={`p-2.5 rounded-md text-left transition-all ${
                    isActive
                      ? "bg-[#FCF6E3] text-[#1E2022] shadow-sm border-2 border-[#C69320] font-bold"
                      : "text-stone-600 hover:text-charcoal-900 hover:bg-white/60 border border-transparent"
                  }`}
                >
                  <div className="text-xs font-mono font-semibold flex items-center justify-between">
                    <span>{tab.title}</span>
                    {isActive && (
                      <span className="w-2 h-2 rounded-full bg-[#C69320]" />
                    )}
                  </div>
                  <div className="text-[10px] text-stone-500 font-sans mt-0.5 truncate">
                    {tab.sub}
                  </div>
                </button>
              );
            })}
          </div>

          {/* Preset Buttons Bar for Active Tab */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5 px-0.5">
            <div className="flex flex-wrap items-center gap-1.5 text-xs font-mono">
              <span className="text-[10px] uppercase text-stone-400 font-semibold mr-0.5">
                Sample Presets:
              </span>

              {isSamplePresetMode && !isAuditCleared && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono font-medium bg-[#FCF6E3] border border-[#E5C87A] text-[#8C6510]">
                  <span className="w-1.5 h-1.5 rounded-full bg-[#C69320]" />
                  Sample Preset Mode — Upload your own document anytime
                </span>
              )}

              {activeModule === "subcontract_tender" && (
                <>
                  {SUBCONTRACT_PRESETS.map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => handleSelectPreset(p)}
                      className="px-2.5 py-1 rounded border border-[#E5C87A] bg-[#FCF6E3] hover:bg-[#F6ECBF] text-[#8C6510] text-[11px] font-semibold transition-all shadow-xs"
                    >
                      {p.title}
                    </button>
                  ))}
                </>
              )}

              {activeModule === "change_order" && (
                <>
                  {CHANGE_ORDER_PRESETS.map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => handleSelectPreset(p)}
                      className="px-2.5 py-1 rounded border border-[#E5C87A] bg-[#FCF6E3] hover:bg-[#F6ECBF] text-[#8C6510] text-[11px] font-semibold transition-all shadow-xs"
                    >
                      {p.title}
                    </button>
                  ))}
                </>
              )}

              {activeModule === "coi_compliance" && (
                <>
                  {COI_PRESETS.map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => handleSelectPreset(p)}
                      className="px-2.5 py-1 rounded border border-[#E5C87A] bg-[#FCF6E3] hover:bg-[#F6ECBF] text-[#8C6510] text-[11px] font-semibold transition-all shadow-xs"
                    >
                      {p.title}
                    </button>
                  ))}
                </>
              )}

              {activeModule === "pay_application" && (
                <button
                  type="button"
                  onClick={() => {
                    setPayAppAudit(PAY_APP_PRESET);
                    setIsSamplePresetMode(true);
                    setIsAuditCleared(false);
                  }}
                  className="px-2.5 py-1 rounded border border-[#E5C87A] bg-[#FCF6E3] hover:bg-[#F6ECBF] text-[#8C6510] text-[11px] font-semibold transition-all shadow-xs"
                >
                  AIA G702 / G703 Draw #06 & Partial Lien Waiver
                </button>
              )}
            </div>

            <div className="flex items-center gap-2">
              {/* Subtle Clear / New Audit Button */}
              <button
                type="button"
                onClick={handleClearAudit}
                className="text-[11px] font-mono px-2.5 py-1 rounded border border-stone-300 bg-white hover:bg-stone-100 text-stone-700 flex items-center gap-1.5 transition-all shadow-xs"
                title="Clear sample preset data to open a blank document upload dropzone"
              >
                <RotateCcw className="w-3 h-3 text-stone-400" />
                <span>Clear / New Audit</span>
              </button>

              <button
                type="button"
                onClick={() => handleExecuteAudit()}
                disabled={isLoadingAudit}
                className="text-[11px] font-mono px-3 py-1 rounded bg-[#1E2022] text-[#F7F5F2] hover:bg-[#2A2D30] border border-[#1E2022] flex items-center gap-1.5 transition-all shadow-sm"
              >
                <RefreshCw className={`w-3 h-3 text-[#DFB13B] ${isLoadingAudit ? "animate-spin" : ""}`} />
                <span>Re-Evaluate</span>
              </button>
            </div>
          </div>
        </div>

        {/* =========================================================================
            4. SPLIT-WORKSPACE: LEFT 62% AUDIT FEED / SOV TABLE | RIGHT 38% PUSHBACK
        ========================================================================= */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5 items-start">
          {/* Left Column (62%): Clause Audit Feed OR SOV Table */}
          <div className="lg:col-span-7 xl:col-span-7 space-y-3">
            {isLoadingAudit ? (
              <div className="bg-white border border-[#E4DFD8] rounded-xl p-5 space-y-4 shadow-sm animate-pulse">
                <div className="flex items-center justify-between border-b border-stone-100 pb-3">
                  <div className="flex items-center gap-2.5">
                    <div className="w-5 h-5 rounded bg-stone-200" />
                    <div className="h-4 w-52 bg-stone-200 rounded" />
                  </div>
                  <div className="h-4 w-28 bg-stone-100 rounded" />
                </div>
                <div className="space-y-3">
                  <div className="bg-stone-50/80 border border-stone-200/70 rounded-lg p-3.5 space-y-2">
                    <div className="flex justify-between">
                      <div className="h-3.5 w-1/3 bg-stone-200 rounded" />
                      <div className="h-3.5 w-16 bg-stone-200 rounded" />
                    </div>
                    <div className="h-3 w-3/4 bg-stone-100 rounded" />
                    <div className="h-3 w-1/2 bg-stone-100 rounded" />
                  </div>
                  <div className="bg-stone-50/80 border border-stone-200/70 rounded-lg p-3.5 space-y-2">
                    <div className="flex justify-between">
                      <div className="h-3.5 w-2/5 bg-stone-200 rounded" />
                      <div className="h-3.5 w-16 bg-stone-200 rounded" />
                    </div>
                    <div className="h-3 w-2/3 bg-stone-100 rounded" />
                    <div className="h-3 w-1/3 bg-stone-100 rounded" />
                  </div>
                  <div className="bg-stone-50/80 border border-stone-200/70 rounded-lg p-3.5 space-y-2">
                    <div className="flex justify-between">
                      <div className="h-3.5 w-1/4 bg-stone-200 rounded" />
                      <div className="h-3.5 w-16 bg-stone-200 rounded" />
                    </div>
                    <div className="h-3 w-4/5 bg-stone-100 rounded" />
                    <div className="h-3 w-2/5 bg-stone-100 rounded" />
                  </div>
                </div>
                <div className="flex items-center justify-between text-[11px] font-mono text-stone-400 pt-1">
                  <span>Evaluating contract provisions against Company Playbook rules...</span>
                  <RefreshCw className="w-3.5 h-3.5 text-[#DFB13B] animate-spin" />
                </div>
              </div>
            ) : activeModule === "pay_application" ? (
              <SOVTable
                payAppData={payAppAudit}
                onWithholdItem={handleToggleWithholdItem}
                withheldItems={withheldSOVItems}
                currency={currency}
                isCleared={isAuditCleared}
                activeRole={activeRole}
                onUploadClick={() => fileInputRef.current?.click()}
              />
            ) : (
              <ClauseAuditFeed
                auditData={currentAuditData}
                module={activeModule}
                currency={currency}
                baselineScopeText={
                  activeModule === "change_order" ? changeOrderBaselineSOW : undefined
                }
                onToggleRedline={handleToggleRedline}
                activeRole={activeRole}
                onDirectorSignOff={handleDirectorSignOff}
                onEscalateToDirector={handleEscalateToDirector}
                onUploadClick={() => fileInputRef.current?.click()}
                isCleared={isAuditCleared}
              />
            )}
          </div>

          {/* Right Column (38%): Commercial Transmittal & Rider (Synced with key) */}
          <div className="lg:col-span-5 xl:col-span-5 sticky top-16">
            <PushbackCoPilot
              key={`${selectedProject.id}-${currency}-${activeModule}-${isAuditCleared}`}
              initialDraft={currentAuditData.pushback_draft}
              findings={currentFindings}
              module={activeModule}
              currency={currency}
              projectName={selectedProject.name}
              withheldItems={withheldSOVItems}
              overbilledAmount={
                activeModule === "pay_application" && !isAuditCleared
                  ? payAppAudit.overbilled_amount
                  : 0
              }
              activeRole={activeRole}
              pendingDirectorSignOffCount={
                isAuditCleared ? 0 : pendingDirectorItems.length
              }
              isCleared={isAuditCleared}
              auditId={currentAuditData.audit_id}
            />
          </div>
        </div>
      </main>

      {/* =========================================================================
          5. SLIDE-OVER GOVERNANCE DRAWERS & PRINTABLE EXPORT MODAL
      ========================================================================= */}
      <TeamAccessDrawer
        isOpen={isTeamDrawerOpen}
        onClose={() => setIsTeamDrawerOpen(false)}
        activeRole={activeRole}
        teamMembers={teamMembers}
        onAddMember={handleAddTeamMember}
        onUpdateRole={handleUpdateRole}
        onRevokeMember={handleRevokeMember}
        auditTrail={auditTrail}
        projectOptions={PROJECT_OPTIONS}
      />

      <PlaybookDrawer
        isOpen={isPlaybookOpen}
        onClose={() => setIsPlaybookOpen(false)}
        currency={currency}
        currentSettings={playbookSettings}
        onSaveSettings={handleSavePlaybook}
        activeRole={activeRole}
        playbookVersion={playbookVersion}
        onRollbackVersion={handleRollbackPlaybook}
        contractStandard={selectedProject.contract_standard}
      />

      <ExecutiveExportModal
        isOpen={isExportModalOpen}
        onClose={() => setIsExportModalOpen(false)}
        auditData={currentAuditData}
        payAppData={activeModule === "pay_application" ? payAppAudit : undefined}
        module={activeModule}
        currency={currency}
        projectName={selectedProject.name}
      />

      <AuditHistoryDrawer
        isOpen={isHistoryDrawerOpen}
        onClose={() => setIsHistoryDrawerOpen(false)}
        onLoadAudit={handleLoadAuditFromHistory}
        activeRole={activeRole}
      />
    </div>
  );
}
