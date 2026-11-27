"use client";

import React, { useState } from "react";
import { UserRole, TeamMember, GovernanceAuditEntry } from "@/lib/types";
import {
  X,
  UserCheck,
  ShieldAlert,
  ShieldCheck,
  UserPlus,
  Trash2,
  Clock,
  Lock,
  Layers,
  ChevronRight,
  Check,
} from "lucide-react";

interface TeamAccessDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  activeRole: UserRole;
  teamMembers: TeamMember[];
  onAddMember: (member: Omit<TeamMember, "id" | "date_added" | "status">) => void;
  onUpdateRole: (id: string, newRole: UserRole) => void;
  onRevokeMember: (id: string) => void;
  auditTrail: GovernanceAuditEntry[];
  projectOptions: { id: string; name: string }[];
}

export function TeamAccessDrawer({
  isOpen,
  onClose,
  activeRole,
  teamMembers,
  onAddMember,
  onUpdateRole,
  onRevokeMember,
  auditTrail,
  projectOptions,
}: TeamAccessDrawerProps) {
  // New member form state
  const [newEmail, setNewEmail] = useState("");
  const [newName, setNewName] = useState("");
  const [newRole, setNewRole] = useState<UserRole>("quantity_surveyor");
  const [newScope, setNewScope] = useState("All Portfolio Sites");
  const [formSuccess, setFormSuccess] = useState<string | null>(null);

  if (!isOpen) return null;

  const isDirector = activeRole === "commercial_director";

  const handleGrantAccess = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newEmail || !newName) return;

    onAddMember({
      name: newName,
      email: newEmail,
      role: newRole,
      project_scope: newScope,
    });

    setFormSuccess(`Access credentials and security clearance issued for ${newName}.`);
    setNewEmail("");
    setNewName("");
    setTimeout(() => setFormSuccess(null), 4000);
  };

  const roleLabelMap: Record<UserRole, { label: string; badge: string }> = {
    commercial_director: {
      label: "Commercial Director",
      badge: "bg-charcoal-900 text-gold-400 border-charcoal-900",
    },
    quantity_surveyor: {
      label: "Quantity Surveyor / Estimator",
      badge: "bg-stone-100 text-charcoal-900 border-stone-300 font-semibold",
    },
    site_project_manager: {
      label: "Site Project Manager",
      badge: "bg-amber-50 text-amber-800 border-amber-200",
    },
  };

  return (
    <div className="fixed inset-0 z-50 overflow-hidden">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-charcoal-900/40 backdrop-blur-sm transition-opacity"
        onClick={onClose}
      />

      <div className="fixed inset-y-0 right-0 max-w-full flex pl-10">
        <div className="w-screen max-w-2xl bg-white border-l border-stone-200 shadow-2xl flex flex-col">
          {/* Drawer Header */}
          <div className="p-4 bg-stone-50 border-b border-stone-200 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="p-2 bg-charcoal-900 text-white rounded-lg">
                <ShieldCheck className="w-4 h-4 text-gold-400" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-xs font-bold font-mono uppercase tracking-wider text-charcoal-900">
                    Governance, Team Access & RBAC
                  </h3>
                  <span className="text-[9px] font-mono px-1.5 py-0.2 rounded bg-stone-200 text-charcoal-800 border border-stone-300 font-bold">
                    ENTERPRISE
                  </span>
                </div>
                <p className="text-[10px] text-stone-500 font-sans mt-0.5">
                  Maker-Checker Separation of Duties & Commercial Authorization Logs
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

          {/* Drawer Body */}
          <div className="flex-1 overflow-y-auto p-5 space-y-6 text-xs font-sans">
            {/* 1. GRANT ACCESS FORM (DIRECTOR ONLY) */}
            <div className="space-y-3">
              <div className="flex items-center justify-between border-b border-stone-200 pb-2">
                <div className="flex items-center gap-1.5">
                  <UserPlus className="w-4 h-4 text-charcoal-900" />
                  <h4 className="text-xs font-bold uppercase tracking-wider font-mono text-charcoal-900">
                    Grant Workspace Security Clearance
                  </h4>
                </div>
                {!isDirector && (
                  <span className="text-[10px] font-mono text-amber-800 bg-amber-50 px-2 py-0.5 rounded border border-amber-200 flex items-center gap-1">
                    <Lock className="w-3 h-3 text-amber-600" />
                    Director Clearance Required
                  </span>
                )}
              </div>

              {isDirector ? (
                <form
                  onSubmit={handleGrantAccess}
                  className="bg-stone-50/70 border border-stone-200 rounded-lg p-3.5 space-y-3"
                >
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="text-[10px] font-mono uppercase text-stone-500 font-semibold block mb-1">
                        Workspace Seat / Title
                      </label>
                      <input
                        type="text"
                        required
                        value={newName}
                        onChange={(e) => setNewName(e.target.value)}
                        placeholder="e.g. Seat 05 — Contracts Specialist"
                        className="w-full text-xs p-2 rounded border border-stone-200 bg-white text-charcoal-900 focus:outline-none focus:ring-1 focus:ring-charcoal-900"
                      />
                    </div>

                    <div>
                      <label className="text-[10px] font-mono uppercase text-stone-500 font-semibold block mb-1">
                        Work Email Address
                      </label>
                      <input
                        type="email"
                        required
                        value={newEmail}
                        onChange={(e) => setNewEmail(e.target.value)}
                        placeholder="contracts@company.com"
                        className="w-full text-xs p-2 rounded border border-stone-200 bg-white text-charcoal-900 focus:outline-none focus:ring-1 focus:ring-charcoal-900 font-mono"
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="text-[10px] font-mono uppercase text-stone-500 font-semibold block mb-1">
                        Assigned Role & Permissions
                      </label>
                      <select
                        value={newRole}
                        onChange={(e) => setNewRole(e.target.value as UserRole)}
                        className="w-full text-xs p-2 rounded border border-stone-200 bg-white text-charcoal-900 focus:outline-none focus:ring-1 focus:ring-charcoal-900 font-mono"
                      >
                        <option value="commercial_director">
                          Commercial Director (Full Admin & Sign-Off)
                        </option>
                        <option value="quantity_surveyor">
                          Quantity Surveyor / Estimator (Maker)
                        </option>
                        <option value="site_project_manager">
                          Site Project Manager (COI & Variation Upload)
                        </option>
                      </select>
                    </div>

                    <div>
                      <label className="text-[10px] font-mono uppercase text-stone-500 font-semibold block mb-1">
                        Project Site Scope
                      </label>
                      <select
                        value={newScope}
                        onChange={(e) => setNewScope(e.target.value)}
                        className="w-full text-xs p-2 rounded border border-stone-200 bg-white text-charcoal-900 focus:outline-none focus:ring-1 focus:ring-charcoal-900"
                      >
                        <option value="All Portfolio Sites">
                          All Portfolio Sites (Executive Wide)
                        </option>
                        {projectOptions.map((p) => (
                          <option key={p.id} value={p.name}>
                            {p.name}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  {formSuccess && (
                    <div className="p-2 rounded bg-sage-50 border border-sage-300 text-sage-900 text-xs font-mono flex items-center gap-2">
                      <Check className="w-3.5 h-3.5 text-sage-700" />
                      <span>{formSuccess}</span>
                    </div>
                  )}

                  <div className="pt-1 flex justify-end">
                    <button
                      type="submit"
                      className="px-4 py-2 rounded bg-charcoal-900 text-white font-mono text-xs font-bold hover:bg-charcoal-800 transition-all shadow-sm flex items-center gap-1.5"
                    >
                      <UserPlus className="w-3.5 h-3.5 text-gold-400" />
                      <span>Grant Access Clearance</span>
                    </button>
                  </div>
                </form>
              ) : (
                <div className="p-3.5 rounded-lg bg-stone-50 border border-stone-200 text-stone-600 flex items-start gap-3">
                  <Lock className="w-4 h-4 text-stone-400 shrink-0 mt-0.5" />
                  <p className="text-xs leading-relaxed">
                    User provisioning and security roles are restricted to{" "}
                    <strong className="text-charcoal-900">Commercial Directors</strong>.
                    Switch your active role in the top header to access role provisioning.
                  </p>
                </div>
              )}
            </div>

            {/* 2. WORKSPACE ROSTER TABLE */}
            <div className="space-y-3">
              <div className="flex items-center justify-between border-b border-stone-200 pb-2">
                <div className="flex items-center gap-1.5">
                  <UserCheck className="w-4 h-4 text-charcoal-900" />
                  <h4 className="text-xs font-bold uppercase tracking-wider font-mono text-charcoal-900">
                    Active Team Roster & Permission Tier
                  </h4>
                </div>
                <span className="text-[10px] font-mono text-stone-500">
                  {teamMembers.length} Verified Users
                </span>
              </div>

              <div className="border border-stone-200 rounded-lg overflow-hidden bg-white shadow-sm">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="bg-stone-50 border-b border-stone-200 text-[10px] font-mono uppercase text-stone-500">
                      <th className="py-2.5 px-3">Team Member</th>
                      <th className="py-2.5 px-3">Role Tier</th>
                      <th className="py-2.5 px-3">Project Scope</th>
                      <th className="py-2.5 px-3 text-right">Clearance Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-stone-100">
                    {teamMembers.map((member) => (
                      <tr key={member.id} className="hover:bg-stone-50/60 transition-colors">
                        <td className="py-2.5 px-3">
                          <div className="font-semibold text-charcoal-900">{member.name}</div>
                          <div className="text-[10px] text-stone-500 font-mono">{member.email}</div>
                        </td>
                        <td className="py-2.5 px-3 font-mono">
                          {isDirector ? (
                            <select
                              value={member.role}
                              onChange={(e) => onUpdateRole(member.id, e.target.value as UserRole)}
                              className="text-[11px] p-1 rounded border border-stone-200 bg-stone-50 text-charcoal-900 focus:outline-none"
                            >
                              <option value="commercial_director">Commercial Director</option>
                              <option value="quantity_surveyor">Quantity Surveyor</option>
                              <option value="site_project_manager">Site Project Manager</option>
                            </select>
                          ) : (
                            <span
                              className={`inline-block px-1.5 py-0.5 rounded text-[10px] border ${roleLabelMap[member.role].badge}`}
                            >
                              {roleLabelMap[member.role].label}
                            </span>
                          )}
                        </td>
                        <td className="py-2.5 px-3">
                          <span className="text-[11px] font-medium text-stone-700 truncate max-w-[150px] block">
                            {member.project_scope}
                          </span>
                        </td>
                        <td className="py-2.5 px-3 text-right">
                          {isDirector ? (
                            <button
                              type="button"
                              onClick={() => onRevokeMember(member.id)}
                              className="text-[11px] font-mono text-crimson-700 hover:text-crimson-800 hover:underline inline-flex items-center gap-1"
                              title="Revoke Access"
                            >
                              <Trash2 className="w-3 h-3" />
                              <span>Revoke</span>
                            </button>
                          ) : (
                            <span className="text-[10px] font-mono text-stone-400">
                              Locked
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* 3. GOVERNANCE & SIGN-OFF AUDIT TRAIL */}
            <div className="space-y-3">
              <div className="flex items-center justify-between border-b border-stone-200 pb-2">
                <div className="flex items-center gap-1.5">
                  <Clock className="w-4 h-4 text-charcoal-900" />
                  <h4 className="text-xs font-bold uppercase tracking-wider font-mono text-charcoal-900">
                    Governance & Sign-Off Audit Trail
                  </h4>
                </div>
                <span className="text-[10px] font-mono text-stone-500">
                  Immutable Record
                </span>
              </div>

              <div className="space-y-2">
                {auditTrail.map((entry) => {
                  const isApproval = entry.action_type === "DIRECTOR_SIGN_OFF";
                  const isEscalation = entry.action_type === "VARIATION_ESCALATED";

                  return (
                    <div
                      key={entry.id}
                      className={`p-3 rounded-lg border text-xs space-y-1 transition-all ${
                        isApproval
                          ? "bg-sage-50/50 border-sage-200"
                          : isEscalation
                          ? "bg-amber-50/50 border-amber-200"
                          : "bg-stone-50/50 border-stone-200"
                      }`}
                    >
                      <div className="flex items-center justify-between text-[10px] font-mono text-stone-500">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-charcoal-900">
                            {entry.actor_name}
                          </span>
                          <span className="px-1.5 py-0.2 rounded bg-white border border-stone-200 uppercase">
                            {entry.actor_role.replace(/_/g, " ")}
                          </span>
                        </div>
                        <span>{entry.timestamp}</span>
                      </div>

                      <div className="font-medium text-charcoal-900">
                        {entry.description}
                      </div>

                      {entry.project_reference && (
                        <div className="text-[10px] text-stone-500 font-mono">
                          Site: {entry.project_reference}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Drawer Footer */}
          <div className="p-3.5 bg-stone-50 border-t border-stone-200 flex items-center justify-between text-[11px] font-mono text-stone-500">
            <span>Governance Framework: ISO 19650 / FIDIC Contract Control</span>
            <button
              type="button"
              onClick={onClose}
              className="px-3 py-1.5 rounded border border-stone-300 bg-white text-charcoal-900 font-bold hover:bg-stone-100"
            >
              Close Drawer
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
