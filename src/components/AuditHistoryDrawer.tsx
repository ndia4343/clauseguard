"use client";

import React, { useState, useEffect, useCallback } from "react";
import { ConstructionAuditResponse, UserRole } from "@/lib/types";
import {
  TenantAuditSummary,
  listTenantAudits,
  getTenantAuditById,
  deleteTenantAudit,
} from "@/lib/auditService";
import {
  X,
  Search,
  Trash2,
  RotateCcw,
  RefreshCw,
  FolderArchive,
  CheckCircle2,
  Clock,
  Layers,
  FileText,
  AlertCircle,
} from "lucide-react";

interface AuditHistoryDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  onLoadAudit: (audit: ConstructionAuditResponse) => void;
  activeRole: UserRole;
}

export function AuditHistoryDrawer({
  isOpen,
  onClose,
  onLoadAudit,
  activeRole,
}: AuditHistoryDrawerProps) {
  const [audits, setAudits] = useState<TenantAuditSummary[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [selectedModule, setSelectedModule] = useState<string>("ALL");
  const [auditPendingDelete, setAuditPendingDelete] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState<boolean>(false);
  const [loadingAuditId, setLoadingAuditId] = useState<string | null>(null);

  const fetchAudits = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    const filterType = selectedModule === "ALL" ? undefined : selectedModule;
    const res = await listTenantAudits(filterType);
    if (res.success) {
      setAudits(res.data);
    } else {
      setError(res.error || "Failed to load audit records.");
    }
    setIsLoading(false);
  }, [selectedModule]);

  useEffect(() => {
    if (isOpen) {
      fetchAudits();
    }
  }, [isOpen, fetchAudits]);

  if (!isOpen) return null;

  const isDirector = activeRole === "commercial_director";

  const handleSelectToLoad = async (auditId: string) => {
    setLoadingAuditId(auditId);
    setError(null);
    const res = await getTenantAuditById(auditId);
    setLoadingAuditId(null);
    if (res.success && res.data) {
      onLoadAudit(res.data);
      onClose();
    } else {
      setError(res.error || "Failed to load complete audit record.");
    }
  };

  const handleConfirmDelete = async (auditId: string) => {
    setIsDeleting(true);
    const res = await deleteTenantAudit(auditId);
    setIsDeleting(false);
    setAuditPendingDelete(null);
    if (res.success) {
      setAudits((prev) => prev.filter((a) => a.audit_id !== auditId));
    } else {
      setError(res.error || "Failed to delete audit record.");
    }
  };

  const filteredAudits = audits.filter((a) => {
    const q = searchQuery.toLowerCase().trim();
    if (!q) return true;
    return (
      a.audit_id.toLowerCase().includes(q) ||
      a.project_reference.toLowerCase().includes(q) ||
      a.contract_standard.toLowerCase().includes(q) ||
      a.doc_type.toLowerCase().includes(q)
    );
  });

  const moduleTabs = [
    { id: "ALL", label: "All Packages" },
    { id: "subcontract_tender", label: "Subcontracts" },
    { id: "change_order", label: "Variations" },
    { id: "coi_compliance", label: "COI" },
    { id: "pay_application", label: "Pay Apps" },
  ];

  return (
    <div className="fixed inset-0 z-50 overflow-hidden">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-charcoal-900/40 backdrop-blur-sm transition-opacity"
        onClick={onClose}
      />

      <div className="fixed inset-y-0 right-0 max-w-full flex pl-10">
        <div className="w-screen max-w-2xl bg-white border-l border-[#E4DFD8] shadow-2xl flex flex-col font-sans">
          {/* Header */}
          <div className="p-4 bg-stone-50 border-b border-[#E4DFD8] flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="p-2 bg-[#1E2022] text-white rounded-lg">
                <FolderArchive className="w-4 h-4 text-[#DFB13B]" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-xs font-bold font-mono uppercase tracking-wider text-[#1E2022]">
                    Audit History & Saved Documents
                  </h3>
                  <span className="text-[9px] font-mono px-1.5 py-0.2 rounded bg-[#FCF6E3] text-[#8C6510] border border-[#E5C87A] font-bold">
                    VAULT
                  </span>
                </div>
                <p className="text-[10px] text-stone-500 font-sans mt-0.5">
                  Tenant-Isolated Commercial Risk Assessments & Saved Findings
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={fetchAudits}
                disabled={isLoading}
                className="p-1.5 rounded text-stone-500 hover:text-[#1E2022] hover:bg-stone-200 transition-colors"
                title="Refresh audit history"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? "animate-spin" : ""}`} />
              </button>
              <button
                type="button"
                onClick={onClose}
                className="p-1.5 rounded text-stone-400 hover:text-[#1E2022] hover:bg-stone-200 transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Search & Filter Bar */}
          <div className="p-3 bg-white border-b border-stone-200 space-y-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-stone-400 absolute left-2.5 top-2.5" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search by project name, audit ID, or standard..."
                className="w-full pl-8 pr-3 py-1.5 text-xs font-sans rounded border border-[#E4DFD8] bg-stone-50 focus:bg-white focus:outline-none focus:ring-1 focus:ring-[#1E2022]"
              />
            </div>

            <div className="flex items-center gap-1 overflow-x-auto text-xs font-mono scrollbar-none">
              {moduleTabs.map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setSelectedModule(tab.id)}
                  className={`px-2.5 py-1 rounded text-[10px] font-semibold whitespace-nowrap transition-all border ${
                    selectedModule === tab.id
                      ? "bg-[#1E2022] text-[#F7F5F2] border-[#1E2022]"
                      : "bg-white text-stone-600 border-stone-200 hover:bg-stone-50"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          {/* Error Banner */}
          {error && (
            <div className="p-3 bg-crimson-50 border-b border-crimson-200 text-xs font-mono text-crimson-900 flex items-center justify-between">
              <div className="flex items-center gap-1.5">
                <AlertCircle className="w-3.5 h-3.5 text-crimson-700 shrink-0" />
                <span>{error}</span>
              </div>
              <button
                type="button"
                onClick={() => setError(null)}
                className="text-crimson-700 font-bold ml-2 text-sm leading-none"
              >
                ✕
              </button>
            </div>
          )}

          {/* Audit List Container */}
          <div className="flex-1 overflow-y-auto p-4 space-y-2.5">
            {isLoading ? (
              <div className="p-8 text-center text-xs font-mono text-stone-500 space-y-2">
                <RefreshCw className="w-5 h-5 text-stone-400 animate-spin mx-auto" />
                <p>Loading tenant audit repository...</p>
              </div>
            ) : filteredAudits.length === 0 ? (
              <div className="p-8 text-center bg-stone-50/70 border border-dashed border-stone-300 rounded-xl space-y-2">
                <Layers className="w-8 h-8 text-stone-400 mx-auto" />
                <h4 className="text-xs font-bold font-mono uppercase text-[#1E2022]">
                  No Saved Audits Found
                </h4>
                <p className="text-[11px] text-stone-500 max-w-sm mx-auto">
                  {searchQuery
                    ? "No audit records match your search criteria."
                    : "No saved evaluation records in this tenant vault yet. Run an audit from the main dashboard to evaluate contract risk."}
                </p>
              </div>
            ) : (
              filteredAudits.map((item) => {
                const isSelectedForDelete = auditPendingDelete === item.audit_id;
                const isBeingLoaded = loadingAuditId === item.audit_id;

                const scoreColor =
                  item.overall_risk_score >= 90
                    ? "text-[#2E7D5B]"
                    : item.overall_risk_score >= 75
                    ? "text-[#D9822B]"
                    : "text-[#C83E3B]";

                const formattedDate = item.created_at
                  ? item.created_at.replace("T", " ").slice(0, 16)
                  : "Recent";

                return (
                  <div
                    key={item.audit_id}
                    className="p-3 bg-white border border-[#E4DFD8] hover:border-stone-300 rounded-lg shadow-xs transition-all space-y-2"
                  >
                    {/* Header Row */}
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="text-[10px] font-mono font-bold px-1.5 py-0.2 rounded bg-stone-100 text-charcoal-900 border border-stone-200">
                            {item.audit_id}
                          </span>
                          <span className="text-[9.5px] font-mono uppercase font-semibold text-stone-500">
                            {item.doc_type.replace(/_/g, " ")}
                          </span>
                          <span className="text-[9.5px] font-mono font-semibold px-1 rounded bg-[#FCF6E3] text-[#8C6510] border border-[#E5C87A]">
                            {item.contract_standard}
                          </span>
                        </div>
                        <h4 className="text-xs font-bold text-charcoal-900 mt-1 truncate">
                          {item.project_reference}
                        </h4>
                      </div>

                      {/* Score Pill */}
                      <div className="text-right shrink-0">
                        <span className={`text-sm font-bold font-mono ${scoreColor}`}>
                          {item.overall_risk_score}/100
                        </span>
                        <span className="text-[9.5px] font-mono text-stone-500 uppercase block">
                          {item.compliance_status.replace(/_/g, " ")}
                        </span>
                      </div>
                    </div>

                    {/* Metadata & Actions Footer */}
                    <div className="flex items-center justify-between pt-1 border-t border-stone-100 text-[10px] font-mono text-stone-500">
                      <div className="flex items-center gap-1 text-stone-400">
                        <Clock className="w-3 h-3" />
                        <span>{formattedDate}</span>
                      </div>

                      <div className="flex items-center gap-2">
                        {isSelectedForDelete ? (
                          <div className="flex items-center gap-1.5 bg-crimson-50 px-2 py-0.5 rounded border border-crimson-200">
                            <span className="text-[10px] text-crimson-800 font-semibold">
                              Delete this audit?
                            </span>
                            <button
                              type="button"
                              onClick={() => handleConfirmDelete(item.audit_id)}
                              disabled={isDeleting}
                              className="text-[10px] font-bold text-crimson-700 hover:text-crimson-900 underline"
                            >
                              {isDeleting ? "Deleting..." : "Yes, Delete"}
                            </button>
                            <button
                              type="button"
                              onClick={() => setAuditPendingDelete(null)}
                              className="text-[10px] text-stone-600 hover:text-black font-semibold ml-1"
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => handleSelectToLoad(item.audit_id)}
                              disabled={isBeingLoaded}
                              className="px-2.5 py-1 rounded bg-[#1E2022] hover:bg-[#2A2D30] text-[#F7F5F2] font-mono text-[10.5px] font-bold flex items-center gap-1 transition-all shadow-xs"
                              title="Load audit record and findings into active workspace"
                            >
                              <RotateCcw className={`w-3 h-3 text-[#DFB13B] ${isBeingLoaded ? "animate-spin" : ""}`} />
                              <span>{isBeingLoaded ? "Loading..." : "Load Audit"}</span>
                            </button>

                            {isDirector && (
                              <button
                                type="button"
                                onClick={() => setAuditPendingDelete(item.audit_id)}
                                className="p-1 rounded text-stone-400 hover:text-crimson-700 hover:bg-stone-100 transition-colors"
                                title="Delete audit record"
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </button>
                            )}
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Footer */}
          <div className="p-3.5 bg-stone-50 border-t border-[#E4DFD8] flex items-center justify-between text-[11px] font-mono text-stone-500">
            <span>
              {audits.length} record{audits.length === 1 ? "" : "s"} stored in organization vault
            </span>
            <button
              type="button"
              onClick={onClose}
              className="px-3 py-1.5 rounded border border-stone-300 bg-white text-charcoal-900 font-bold hover:bg-stone-100"
            >
              Close
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
