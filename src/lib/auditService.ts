/**
 * Tenant Audit History & Repository Service
 * 
 * Interacts with server-side tenant persistence endpoints:
 * - GET /api/tenant/audits (Lists past audits within caller's org)
 * - GET /api/tenant/audits/{audit_id} (Retrieves saved audit record & findings)
 * - DELETE /api/tenant/audits/{audit_id} (Deletes saved audit record)
 * 
 * Strictly preserves server-enforced tenant isolation and exact backend response fields.
 */

import { ConstructionAuditResponse } from "./types";

export interface TenantAuditSummary {
  audit_id: string;
  org_id: string;
  doc_type: string;
  project_reference: string;
  currency: string;
  contract_standard: string;
  overall_risk_score: number;
  risk_grade: string;
  compliance_status: string;
  created_at: string;
}

/**
 * Lists past audit summaries for the authenticated tenant organization.
 */
export async function listTenantAudits(
  docType?: string,
  limit: number = 50
): Promise<{ success: boolean; data: TenantAuditSummary[]; error?: string }> {
  try {
    const url = new URL("/api/tenant/audits", window.location.origin);
    if (docType) url.searchParams.set("doc_type", docType);
    url.searchParams.set("limit", String(limit));

    const res = await fetch(url.toString(), {
      method: "GET",
      credentials: "include",
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      return {
        success: false,
        data: [],
        error: err.detail || `Failed to fetch audit history (${res.status})`,
      };
    }

    const data: TenantAuditSummary[] = await res.json();
    return { success: true, data };
  } catch (e: any) {
    return { success: false, data: [], error: e.message || "Network error loading audit history." };
  }
}

/**
 * Retrieves a single complete audit record with all findings and workflow metrics.
 */
export async function getTenantAuditById(
  auditId: string
): Promise<{ success: boolean; data?: ConstructionAuditResponse; error?: string }> {
  try {
    const res = await fetch(`/api/tenant/audits/${encodeURIComponent(auditId)}`, {
      method: "GET",
      credentials: "include",
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      return {
        success: false,
        error: err.detail || `Audit ${auditId} not found (${res.status})`,
      };
    }

    const raw = await res.json();
    // Normalize into ConstructionAuditResponse shape
    const normalized: ConstructionAuditResponse = {
      audit_id: raw.audit_id,
      doc_type: raw.doc_type,
      currency: raw.currency,
      contract_standard: raw.contract_standard,
      project_reference: raw.project_reference,
      audit_timestamp: raw.audit_timestamp || raw.created_at,
      overall_risk_score: raw.overall_risk_score,
      risk_grade: raw.risk_grade,
      compliance_status: raw.compliance_status,
      site_clearance_verdict: raw.site_clearance_verdict,
      executive_summary: raw.executive_summary,
      workflow_metrics: raw.workflow_metrics || {},
      findings: raw.findings || [],
      mandatory_action_items: raw.mandatory_action_items || [],
      pushback_draft: raw.pushback_draft,
    };

    return { success: true, data: normalized };
  } catch (e: any) {
    return { success: false, error: e.message || "Network error retrieving audit record." };
  }
}

/**
 * Deletes an audit record strictly within caller's tenant boundary.
 */
export async function deleteTenantAudit(
  auditId: string
): Promise<{ success: boolean; error?: string }> {
  try {
    const res = await fetch(`/api/tenant/audits/${encodeURIComponent(auditId)}`, {
      method: "DELETE",
      credentials: "include",
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      return {
        success: false,
        error: err.detail || `Failed to delete audit (${res.status})`,
      };
    }

    return { success: true };
  } catch (e: any) {
    return { success: false, error: e.message || "Network error deleting audit record." };
  }
}
