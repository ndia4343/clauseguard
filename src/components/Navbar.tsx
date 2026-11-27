import React from 'react';
import { ShieldCheck, HardHat, FileSpreadsheet, Mail, Cpu, Database } from 'lucide-react';

interface NavbarProps {
  activeTab: 'AUDIT' | 'MARGINS' | 'BRIEF';
  setActiveTab: (tab: 'AUDIT' | 'MARGINS' | 'BRIEF') => void;
  onOpenBriefModal: () => void;
  projectName: string;
}

export const Navbar: React.FC<NavbarProps> = ({
  activeTab,
  setActiveTab,
  onOpenBriefModal,
  projectName,
}) => {
  return (
    <header className="bg-slate-950 border-b border-slate-800 sticky top-0 z-40 backdrop-blur-md">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          {/* Brand */}
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded bg-amber-500 flex items-center justify-center text-slate-950 shadow-md">
              <ShieldCheck className="w-5 h-5 stroke-[2.5]" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-mono text-base font-extrabold tracking-wider text-slate-100">
                  CLAUSE<span className="text-amber-500">GUARD</span>
                </span>
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-amber-400 border border-slate-700">
                  SaaS v1.0
                </span>
              </div>
              <p className="text-[10px] text-slate-400 font-mono tracking-tight hidden sm:block">
                Commercial Construction & Solar Subcontract Risk Engine
              </p>
            </div>
          </div>

          {/* Navigation Tabs */}
          <nav className="flex items-center gap-1 sm:gap-2">
            <button
              onClick={() => setActiveTab('AUDIT')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-mono font-semibold transition-all ${
                activeTab === 'AUDIT'
                  ? 'bg-slate-800 text-amber-400 border border-amber-500/40 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
              }`}
            >
              <HardHat className="w-3.5 h-3.5" />
              <span>TENDER AUDIT</span>
            </button>

            <button
              onClick={() => setActiveTab('MARGINS')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-mono font-semibold transition-all ${
                activeTab === 'MARGINS'
                  ? 'bg-slate-800 text-amber-400 border border-amber-500/40 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
              }`}
            >
              <FileSpreadsheet className="w-3.5 h-3.5" />
              <span>DUCKDB MARGINS</span>
            </button>

            <button
              onClick={onOpenBriefModal}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-md bg-amber-600 hover:bg-amber-500 text-slate-950 font-mono font-bold text-xs transition-all shadow-md ml-2"
            >
              <Mail className="w-3.5 h-3.5" />
              <span>DISPATCH BRIEF</span>
            </button>
          </nav>
        </div>

        {/* Sub-header status bar */}
        <div className="py-2 border-t border-slate-900 flex flex-wrap items-center justify-between text-[11px] font-mono text-slate-400 gap-2">
          <div className="flex items-center gap-2">
            <span className="text-slate-400">ACTIVE PROJECT:</span>
            <span className="text-amber-400 font-bold truncate max-w-xs sm:max-w-md">{projectName}</span>
          </div>

          <div className="flex items-center gap-4">
            <div className="flex items-center gap-1.5">
              <Cpu className="w-3 h-3 text-emerald-400" />
              <span>FastAPI Serverless: <span className="text-emerald-400">/api/index.py</span></span>
            </div>
            <div className="flex items-center gap-1.5">
              <Database className="w-3 h-3 text-amber-400" />
              <span>Storage: <span className="text-amber-400">DuckDB (/tmp)</span></span>
            </div>
          </div>
        </div>
      </div>
    </header>
  );
};
