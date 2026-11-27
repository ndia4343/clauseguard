import React, { useState } from 'react';
import { MissingScopeGap } from '@/lib/types';
import { RiskBadge } from './RiskBadge';
import { FileText, Copy, Check, Wrench, AlertTriangle } from 'lucide-react';

interface ScopeGapCardProps {
  gap: MissingScopeGap;
}

export const ScopeGapCard: React.FC<ScopeGapCardProps> = ({ gap }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(gap.contractual_qualification_fix);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-lg overflow-hidden shadow-sm hover:border-slate-700 transition-all">
      <div className="bg-slate-950 px-4 py-3 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-slate-800 text-amber-400 border border-slate-700">
            {gap.gap_id}
          </span>
          <span className="font-mono text-xs text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
            <Wrench className="w-3.5 h-3.5 text-slate-500" />
            {gap.trade_discipline}
          </span>
        </div>
        <RiskBadge severity={gap.severity} size="sm" />
      </div>

      <div className="p-4 space-y-3.5">
        <div>
          <h4 className="text-sm font-bold text-slate-100 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-400" />
            {gap.missing_scope_title}
          </h4>
          <p className="text-xs text-slate-300 mt-2 leading-relaxed bg-slate-950/40 p-3 rounded border border-slate-800/60">
            <strong className="text-slate-200">Financial Exposure Rationale: </strong>
            {gap.exposure_rationale}
          </p>
        </div>

        {/* Contractual Qualification Fix */}
        <div className="bg-slate-950 border border-amber-950/70 rounded-md p-3">
          <div className="flex items-center justify-between pb-1.5 mb-2 border-b border-slate-800/60">
            <div className="flex items-center gap-1.5">
              <FileText className="w-3.5 h-3.5 text-amber-400" />
              <span className="text-[11px] font-mono font-bold uppercase text-amber-400 tracking-wider">
                Recommended Tender Submission Qualification:
              </span>
            </div>
            <button
              onClick={handleCopy}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-[11px] font-mono transition-colors border border-slate-700"
            >
              {copied ? (
                <>
                  <Check className="w-3 h-3 text-emerald-400" />
                  <span className="text-emerald-400">COPIED QUALIFICATION</span>
                </>
              ) : (
                <>
                  <Copy className="w-3 h-3 text-slate-400" />
                  <span>COPY QUALIFICATION</span>
                </>
              )}
            </button>
          </div>
          <div className="font-mono text-xs text-amber-200/90 leading-relaxed bg-amber-950/20 p-2.5 rounded border border-amber-900/30">
            {gap.contractual_qualification_fix}
          </div>
        </div>
      </div>
    </div>
  );
};
