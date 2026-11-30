"use client";

import React, { useState, useRef, useEffect } from "react";
import { ClauseGuardLogo } from "@/components/ClauseGuardLogo";
import { ProjectOption, UserRole, CurrencyCode } from "@/lib/types";
import { CURRENCY_LIST } from "@/lib/constructionPresets";
import {
  Upload,
  FileDown,
  FolderArchive,
  Users,
  Sliders,
  Menu,
  X,
  ChevronDown,
  Shield,
  Layers,
  Sparkles,
  LogOut,
} from "lucide-react";

export interface NavigationHeaderProps {
  selectedProject: ProjectOption;
  availableProjects: ProjectOption[];
  onSelectProject: (project: ProjectOption) => void;
  activeRole: UserRole;
  onRoleSwitch: (role: UserRole) => void;
  currency: CurrencyCode;
  onCurrencyChange: (currency: CurrencyCode) => void;
  authSession: {
    isAuthenticated: boolean;
    isDemoAuth: boolean;
  };
  onUploadClick: () => void;
  onOpenExportModal: () => void;
  onOpenHistoryDrawer: () => void;
  onOpenTeamDrawer: () => void;
  onOpenPlaybookDrawer: () => void;
  fileInputRef: React.RefObject<HTMLInputElement>;
  onFileUpload: (e: React.ChangeEvent<HTMLInputElement>) => void;
  isSitePM?: boolean;
}

export function NavigationHeader({
  selectedProject,
  availableProjects,
  onSelectProject,
  activeRole,
  onRoleSwitch,
  currency,
  onCurrencyChange,
  authSession,
  onUploadClick,
  onOpenExportModal,
  onOpenHistoryDrawer,
  onOpenTeamDrawer,
  onOpenPlaybookDrawer,
  fileInputRef,
  onFileUpload,
  isSitePM = false,
}: NavigationHeaderProps) {
  const [isMoreMenuOpen, setIsMoreMenuOpen] = useState<boolean>(false);
  const [isMobileDrawerOpen, setIsMobileDrawerOpen] = useState<boolean>(false);
  const [isSigningOut, setIsSigningOut] = useState<boolean>(false);
  const [signOutError, setSignOutError] = useState<string | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  const handleSignOut = async () => {
    setIsSigningOut(true);
    setSignOutError(null);
    try {
      const res = await fetch("/api/auth/logout", {
        method: "POST",
        credentials: "include",
      });
      if (res.ok) {
        window.location.href = "/login";
      } else {
        const errData = await res.json().catch(() => null);
        const msg = errData?.detail || `Logout failed with status ${res.status}`;
        setSignOutError(msg);
        setIsSigningOut(false);
      }
    } catch (err: any) {
      setSignOutError(err.message || "Failed to contact authentication server for sign-out.");
      setIsSigningOut(false);
    }
  };

  // Close dropdown on outside click
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setIsMoreMenuOpen(false);
      }
    }
    if (isMoreMenuOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [isMoreMenuOpen]);

  // Lock body scroll when mobile drawer is open
  useEffect(() => {
    if (isMobileDrawerOpen) {
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = "";
    }
    return () => {
      document.body.style.overflow = "";
    };
  }, [isMobileDrawerOpen]);

  const roleLabels: Record<UserRole, { short: string; full: string }> = {
    commercial_director: { short: "Director", full: "Commercial Director (Admin)" },
    quantity_surveyor: { short: "QS", full: "Quantity Surveyor / Estimator" },
    site_project_manager: { short: "Site PM", full: "Site Project Manager" },
  };

  return (
    <header className="sticky top-0 z-40 bg-[#1E2022] border-b border-[#2C2E30] text-[#F7F5F2] shadow-md px-3 sm:px-4 py-2">
      <div className="max-w-[1600px] mx-auto flex items-center justify-between gap-2">
        {/* Left: Logo & Project Selector */}
        <div className="flex items-center gap-2 sm:gap-3 shrink-0 min-w-0">
          <ClauseGuardLogo size="md" variant="dark" showSubtitle={false} />

          <div className="h-4 w-px bg-[#323538] hidden xs:block" />

          {/* Active Project Pill */}
          <div className="flex items-center gap-1.5 bg-[#282A2D] border border-[#3A3D40] rounded-md px-2 py-1 text-xs">
            <span className="text-[10px] font-mono uppercase text-[#A09D98] font-semibold shrink-0 hidden md:inline">
              Project:
            </span>
            <select
              value={selectedProject.id}
              onChange={(e) => {
                const found = availableProjects.find((p) => p.id === e.target.value);
                if (found) {
                  onSelectProject(found);
                }
              }}
              className="bg-transparent font-semibold text-[#F7F5F2] focus:outline-none cursor-pointer pr-1 max-w-[110px] sm:max-w-[160px] md:max-w-[200px] truncate"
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
          {/* Server-Side Session / Demo Auth Badge (Large screens only) */}
          <div className="hidden 2xl:flex items-center">
            {authSession.isAuthenticated && authSession.isDemoAuth ? (
              <div
                className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-amber-950/80 border border-amber-500/70 text-amber-300 text-xs font-mono font-bold shadow-sm"
                title="Demo Auth Mode: Server-signed HMAC session active via secure cookie."
              >
                <span className="w-2 h-2 rounded-full bg-amber-400 animate-pulse" />
                <span>DEMO AUTH MODE</span>
              </div>
            ) : (
              <div
                className="flex items-center gap-1.5 px-2 py-1 rounded-md bg-[#282A2D] border border-[#3A3D40] text-[#A09D98] text-xs font-mono"
                title="Production IdP / SSO authentication required."
              >
                <span className="w-1.5 h-1.5 rounded-full bg-stone-500" />
                <span className="text-[10px] uppercase font-semibold">IdP Required</span>
              </div>
            )}
          </div>

          {/* Active Role Selector Pill */}
          <div className="hidden sm:flex items-center gap-1.5 bg-[#282A2D] border border-[#3A3D40] rounded-md px-2 py-1 text-xs">
            <span className="text-[10px] font-mono uppercase text-[#DFB13B] font-semibold shrink-0">
              Role:
            </span>
            <select
              value={activeRole}
              onChange={(e) => onRoleSwitch(e.target.value as UserRole)}
              className="bg-transparent font-bold text-[#F7F5F2] focus:outline-none cursor-pointer pr-1 max-w-[110px] md:max-w-[160px] truncate"
              title="Switch role to test live permission boundaries"
            >
              <option value="commercial_director" className="bg-[#1E2022] text-[#F7F5F2]">
                Commercial Director
              </option>
              <option value="quantity_surveyor" className="bg-[#1E2022] text-[#F7F5F2]">
                Quantity Surveyor
              </option>
              <option value="site_project_manager" className="bg-[#1E2022] text-[#F7F5F2]">
                Site PM
              </option>
            </select>
          </div>

          {/* Multi-Currency Selector */}
          <div className="flex items-center gap-1 bg-[#282A2D] border border-[#3A3D40] rounded-md px-1.5 py-1 text-xs font-mono">
            <span className="text-[10px] text-[#A09D98] uppercase font-semibold hidden md:inline">
              Curr:
            </span>
            <select
              value={currency}
              onChange={(e) => onCurrencyChange(e.target.value as CurrencyCode)}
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
            onChange={onFileUpload}
            accept=".pdf,.docx,.txt"
            className="hidden"
          />

          {/* Primary Action: Upload Document Button (Always visible) */}
          <button
            type="button"
            onClick={onUploadClick}
            className="px-2.5 py-1.5 rounded-md border border-[#3A3D40] bg-[#282A2D] hover:bg-[#34373B] text-xs font-mono font-semibold text-[#F7F5F2] flex items-center gap-1.5 transition-all shadow-sm whitespace-nowrap"
            title={isSitePM ? "Upload COI / Quote" : "Upload Contract"}
          >
            <Upload className="w-3.5 h-3.5 text-[#DFB13B]" />
            <span className="hidden xs:inline">Upload</span>
          </button>

          {/* Large Screen Buttons (>= 1366px / xl): Full set of governance tools */}
          <div className="hidden xl:flex items-center gap-1.5">
            {/* Export Audit PDF Button */}
            <button
              type="button"
              onClick={onOpenExportModal}
              className="px-2.5 py-1.5 rounded-md border border-[#3A3D40] bg-[#282A2D] hover:bg-[#34373B] text-xs font-mono font-semibold text-[#F7F5F2] flex items-center gap-1.5 transition-all shadow-sm whitespace-nowrap"
              title="Export Audit PDF"
            >
              <FileDown className="w-3.5 h-3.5 text-[#DFB13B]" />
              <span>Export PDF</span>
            </button>

            {/* Audit History Vault Trigger */}
            <button
              type="button"
              onClick={onOpenHistoryDrawer}
              className="px-2.5 py-1.5 rounded-md border border-[#3A3D40] bg-[#282A2D] hover:bg-[#34373B] text-xs font-mono font-semibold text-[#F7F5F2] flex items-center gap-1.5 transition-all shadow-sm whitespace-nowrap"
              title="Audit History & Saved Documents Vault"
            >
              <FolderArchive className="w-3.5 h-3.5 text-[#DFB13B]" />
              <span>Audit History</span>
            </button>

            {/* Team & Access Drawer Button */}
            <button
              type="button"
              onClick={onOpenTeamDrawer}
              className="px-2.5 py-1.5 rounded-md border border-[#3A3D40] bg-[#282A2D] hover:bg-[#34373B] text-xs font-mono font-semibold text-[#F7F5F2] flex items-center gap-1.5 transition-all shadow-sm whitespace-nowrap"
              title="Team & Access Governance"
            >
              <Users className="w-3.5 h-3.5 text-[#DFB13B]" />
              <span>Team & Access</span>
            </button>

            {/* Company Playbook Trigger */}
            <button
              type="button"
              onClick={onOpenPlaybookDrawer}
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

          {/* Medium Screen Dropdown Menu (1024px to 1365px / Laptops & Tablets in landscape) */}
          <div className="hidden lg:flex xl:hidden items-center gap-1.5 relative" ref={menuRef}>
            {/* Playbook Button stays prominent */}
            <button
              type="button"
              onClick={onOpenPlaybookDrawer}
              className="px-2.5 py-1.5 rounded-md border border-[#DFB13B]/60 bg-[#2A251D] hover:bg-[#383024] text-xs font-mono font-bold text-[#F7F5F2] flex items-center gap-1.5 transition-all shadow-sm whitespace-nowrap"
              title="Company Playbook Settings"
            >
              <Sliders className="w-3.5 h-3.5 text-[#DFB13B]" />
              <span>Playbook</span>
            </button>

            {/* Overflow "More Governance" Dropdown */}
            <button
              type="button"
              onClick={() => setIsMoreMenuOpen(!isMoreMenuOpen)}
              className="px-2.5 py-1.5 rounded-md border border-[#3A3D40] bg-[#282A2D] hover:bg-[#34373B] text-xs font-mono font-semibold text-[#F7F5F2] flex items-center gap-1.5 transition-all shadow-sm"
              title="Governance & Export Actions"
            >
              <span>More</span>
              <ChevronDown className={`w-3 h-3 text-[#DFB13B] transition-transform ${isMoreMenuOpen ? "rotate-180" : ""}`} />
            </button>

            {/* Dropdown Menu Panel */}
            {isMoreMenuOpen && (
              <div className="absolute right-0 top-full mt-1.5 w-56 rounded-lg bg-[#242628] border border-[#3A3D40] shadow-xl py-1 z-50 text-xs font-mono animate-fade-in divide-y divide-[#323538]">
                <div className="py-1">
                  <button
                    type="button"
                    onClick={() => {
                      setIsMoreMenuOpen(false);
                      onOpenHistoryDrawer();
                    }}
                    className="w-full text-left px-3 py-2 text-[#F7F5F2] hover:bg-[#34373B] flex items-center gap-2 transition-colors"
                  >
                    <FolderArchive className="w-3.5 h-3.5 text-[#DFB13B]" />
                    <span>Audit History Vault</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setIsMoreMenuOpen(false);
                      onOpenExportModal();
                    }}
                    className="w-full text-left px-3 py-2 text-[#F7F5F2] hover:bg-[#34373B] flex items-center gap-2 transition-colors"
                  >
                    <FileDown className="w-3.5 h-3.5 text-[#DFB13B]" />
                    <span>Export Audit PDF</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setIsMoreMenuOpen(false);
                      onOpenTeamDrawer();
                    }}
                    className="w-full text-left px-3 py-2 text-[#F7F5F2] hover:bg-[#34373B] flex items-center gap-2 transition-colors"
                  >
                    <Users className="w-3.5 h-3.5 text-[#DFB13B]" />
                    <span>Team & Access Control</span>
                  </button>

                  <div className="pt-1 border-t border-[#3A3D40]">
                    <button
                      type="button"
                      onClick={handleSignOut}
                      disabled={isSigningOut}
                      className="w-full text-left px-3 py-2 text-rose-400 hover:bg-rose-950/40 hover:text-rose-300 flex items-center gap-2 transition-colors"
                    >
                      <LogOut className="w-3.5 h-3.5" />
                      <span>{isSigningOut ? "Signing Out..." : "Sign Out"}</span>
                    </button>
                  </div>
                </div>

                {signOutError && (
                  <div className="px-3 py-1 bg-rose-950/80 text-rose-300 text-[10px] border-t border-rose-900 leading-tight">
                    {signOutError}
                  </div>
                )}

                <div className="px-3 py-1.5 text-[10px] text-[#A09D98] flex items-center justify-between border-t border-[#3A3D40]/60">
                  <span>Session:</span>
                  <span className="font-bold text-amber-400">
                    {authSession.isDemoAuth ? "Demo Mode" : "Enterprise SSO"}
                  </span>
                </div>
              </div>
            )}
          </div>

          {/* Small Screen / Mobile Hamburger Toggle (< 1024px) */}
          <button
            type="button"
            onClick={() => setIsMobileDrawerOpen(true)}
            className="lg:hidden p-1.5 rounded-md border border-[#3A3D40] bg-[#282A2D] hover:bg-[#34373B] text-[#F7F5F2] transition-colors"
            title="Open Menu"
          >
            <Menu className="w-4 h-4 text-[#DFB13B]" />
          </button>
        </div>
      </div>

      {/* Mobile Slide-Over Drawer (< 1024px) */}
      {isMobileDrawerOpen && (
        <div className="fixed inset-0 z-50 overflow-hidden lg:hidden">
          {/* Backdrop */}
          <div
            className="absolute inset-0 bg-charcoal-900/60 backdrop-blur-sm transition-opacity"
            onClick={() => setIsMobileDrawerOpen(false)}
          />

          <div className="fixed inset-y-0 right-0 max-w-full flex pl-10">
            <div className="w-screen max-w-xs bg-[#1E2022] border-l border-[#3A3D40] shadow-2xl flex flex-col font-mono text-xs text-[#F7F5F2]">
              {/* Drawer Header */}
              <div className="p-4 border-b border-[#2C2E30] flex items-center justify-between bg-[#242628]">
                <div className="flex items-center gap-2">
                  <ClauseGuardLogo size="sm" variant="dark" showSubtitle={false} />
                  <span className="text-[10px] uppercase font-bold text-[#DFB13B]">Menu</span>
                </div>
                <button
                  type="button"
                  onClick={() => setIsMobileDrawerOpen(false)}
                  className="p-1 rounded text-[#A09D98] hover:text-white hover:bg-[#34373B]"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              {/* Drawer Content */}
              <div className="flex-1 overflow-y-auto p-4 space-y-4">
                {/* Role Switcher in Mobile Drawer */}
                <div className="space-y-1.5">
                  <label className="text-[10px] text-[#A09D98] uppercase font-bold tracking-wider block">
                    Active Security Role
                  </label>
                  <div className="grid grid-cols-1 gap-1.5">
                    {(
                      [
                        { role: "commercial_director", label: "Commercial Director (Admin)" },
                        { role: "quantity_surveyor", label: "Quantity Surveyor / Estimator" },
                        { role: "site_project_manager", label: "Site Project Manager" },
                      ] as const
                    ).map((r) => (
                      <button
                        key={r.role}
                        type="button"
                        onClick={() => {
                          onRoleSwitch(r.role);
                        }}
                        className={`w-full text-left px-2.5 py-2 rounded border text-xs font-semibold transition-all ${
                          activeRole === r.role
                            ? "bg-[#FCF6E3] text-[#1E2022] border-[#DFB13B] font-bold"
                            : "bg-[#282A2D] text-[#F7F5F2] border-[#3A3D40] hover:bg-[#34373B]"
                        }`}
                      >
                        {r.label}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Primary Governance Actions */}
                <div className="pt-2 border-t border-[#2C2E30] space-y-2">
                  <label className="text-[10px] text-[#A09D98] uppercase font-bold tracking-wider block">
                    Governance & Tools
                  </label>

                  <button
                    type="button"
                    onClick={() => {
                      setIsMobileDrawerOpen(false);
                      onOpenPlaybookDrawer();
                    }}
                    className="w-full text-left px-3 py-2.5 rounded-lg border border-[#DFB13B]/60 bg-[#2A251D] hover:bg-[#383024] text-[#F7F5F2] flex items-center justify-between"
                  >
                    <div className="flex items-center gap-2">
                      <Sliders className="w-4 h-4 text-[#DFB13B]" />
                      <span className="font-bold">Company Playbook</span>
                    </div>
                    <span className="text-[9px] bg-[#DFB13B] text-[#1E2022] px-1 py-0.2 rounded font-extrabold">
                      PRO
                    </span>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setIsMobileDrawerOpen(false);
                      onOpenHistoryDrawer();
                    }}
                    className="w-full text-left px-3 py-2.5 rounded-lg border border-[#3A3D40] bg-[#282A2D] hover:bg-[#34373B] text-[#F7F5F2] flex items-center gap-2"
                  >
                    <FolderArchive className="w-4 h-4 text-[#DFB13B]" />
                    <span className="font-semibold">Audit History Vault</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setIsMobileDrawerOpen(false);
                      onOpenExportModal();
                    }}
                    className="w-full text-left px-3 py-2.5 rounded-lg border border-[#3A3D40] bg-[#282A2D] hover:bg-[#34373B] text-[#F7F5F2] flex items-center gap-2"
                  >
                    <FileDown className="w-4 h-4 text-[#DFB13B]" />
                    <span className="font-semibold">Export Audit Brief (PDF)</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setIsMobileDrawerOpen(false);
                      onOpenTeamDrawer();
                    }}
                    className="w-full text-left px-3 py-2.5 rounded-lg border border-[#3A3D40] bg-[#282A2D] hover:bg-[#34373B] text-[#F7F5F2] flex items-center gap-2"
                  >
                    <Users className="w-4 h-4 text-[#DFB13B]" />
                    <span className="font-semibold">Team & Site Access</span>
                  </button>

                  <button
                    type="button"
                    onClick={handleSignOut}
                    disabled={isSigningOut}
                    className="w-full text-left px-3 py-2.5 rounded-lg border border-rose-900/60 bg-rose-950/20 hover:bg-rose-950/40 text-rose-400 flex items-center gap-2 transition-colors"
                  >
                    <LogOut className="w-4 h-4 text-rose-400" />
                    <span className="font-semibold">{isSigningOut ? "Signing Out..." : "Sign Out"}</span>
                  </button>
                </div>

                {signOutError && (
                  <div className="p-2.5 rounded-md bg-rose-950/80 text-rose-300 text-[10px] border border-rose-900 leading-tight">
                    {signOutError}
                  </div>
                )}

                {/* Session Mode Info */}
                <div className="pt-2 border-t border-[#2C2E30] text-[10px] text-[#A09D98] space-y-1">
                  <div className="flex items-center justify-between">
                    <span>Authentication:</span>
                    <span className="font-bold text-amber-400">
                      {authSession.isDemoAuth ? "Demo HMAC Session" : "Enterprise SSO"}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>Currency:</span>
                    <span className="font-bold text-white">{currency}</span>
                  </div>
                </div>
              </div>

              {/* Drawer Footer */}
              <div className="p-3 border-t border-[#2C2E30] bg-[#242628] text-center">
                <button
                  type="button"
                  onClick={() => setIsMobileDrawerOpen(false)}
                  className="w-full py-1.5 rounded border border-[#3A3D40] bg-[#1E2022] text-[#F7F5F2] font-bold hover:bg-[#282A2D]"
                >
                  Close Menu
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
