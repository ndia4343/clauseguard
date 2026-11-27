import React, { useState } from 'react';
import { RedFlagClause } from '@/lib/types';
import { RiskBadge } from './RiskBadge';
import { Copy, Check, ShieldAlert, DollarSign, ArrowRight } from 'lucide-react';

interface ClauseMarkupCardProps {
  clause: RedFlagClause;
}

export const ClauseMarkupCard: React.FC<ClauseMarkupCardProps> = ({ clause }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(clause.recommended_redline);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  // Format strike and insert lines cleanly
  const redlineParts = clause.recommended_redline.split('\n');
  const strikeText = redlineParts.find((l) => l.startsWith('STRIKE:'))?.replace('STRIKE:', '').trim();
  const insertText = redlineParts.find((l) => l.startsWith('INSERT:'))?.replace('INSERT:', '').trim();

  return (
    <div className="bg-slate-900/90 border border-slate-800 rounded-lg overflow-hidden shadow-md hover:border-slate-700 transition-all">
      {/* Header */}
      <div className="bg-slate-950/80 px-4 py-3 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-slate-800 text-amber-400 border border-slate-700">
            {clause.clause_id}
          </span>
          <h4 className="text-sm font-bold text-slate-100 tracking-tight">{clause.clause_title}</h4>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-[11px] font-mono text-slate-400 uppercase tracking-wider hidden sm:inline">
            {clause.risk_category.replace(/_/g, ' ')}
          </span>
          <RiskBadge severity={clause.severity} size="sm" />
        </div>
      </div>

      <div className="p-4 space-y-4">
        {/* Verbatim Excerpt */}
        <div>
          <div className="text-[11px] font-mono uppercase text-slate-400 mb-1 flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-red-400" />
            Verbatim Subcontract Excerpt:
          </div>
          <div className="bg-slate-950 border border-red-950/60 rounded p-3 text-xs text-red-200/90 font-mono leading-relaxed relative">
            <div className="absolute top-2 right-2 text-[10px] text-red-500/60 uppercase tracking-widest font-mono">
              AS DRAFTED BY GENERAL CONTRACTOR
            </div>
            &ldquo;{clause.verbatim_excerpt}&rdquo;
          </div>
        </div>

        {/* Commercial Risk Analysis & Exposure */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div className="md:col-span-2 bg-slate-950/40 border border-slate-800/80 rounded p-3">
            <div className="text-[11px] font-mono uppercase text-slate-400 mb-1 flex items-center gap-1.5">
              <ShieldAlert className="w-3.5 h-3.5 text-amber-500" />
              Commercial Risk Analysis:
            </div>
            <p className="text-xs text-slate-300 leading-relaxed">{clause.commercial_risk_analysis}</p>
          </div>

          <div className="bg-red-950/20 border border-red-900/40 rounded p-3 flex flex-col justify-between">
            <div>
              <div className="text-[11px] font-mono uppercase text-red-400 mb-1 flex items-center gap-1">
                <DollarSign className="w-3.5 h-3.5 text-red-400" />
                Exposure Estimate:
              </div>
              <div className="text-xs font-mono font-bold text-red-300 leading-tight">
                {clause.estimated_financial_exposure}
              </div>
            </div>
            <div className="text-[10px] text-slate-400 mt-2">Immediate direct backcharge exposure</div>
          </div>
        </div>

        {/* Plain-English Recommended Redline */}
        <div className="bg-slate-950 border border-emerald-950/80 rounded-lg p-3.5">
          <div className="flex items-center justify-between pb-2 mb-2 border-b border-slate-800/80">
            <div className="flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-emerald-500" />
              <span className="text-xs font-mono font-bold uppercase text-emerald-400 tracking-wider">
                Plain-English Negotiation Redline (Markup Language)
              </span>
            </div>
            <button
              onClick={handleCopy}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-mono transition-colors border border-slate-700"
            >
              {copied ? (
                <>
                  <Check className="w-3 h-3 text-emerald-400" />
                  <span className="text-emerald-400">COPIED REDLINE</span>
                </>
              ) : (
                <>
                  <Copy className="w-3 h-3 text-slate-400" />
                  <span>COPY TO MARKUP</span>
                </>
              )}
            </button>
          </div>

          <div className="space-y-2 text-xs font-mono">
            {strikeText ? (
              <div className="bg-red-950/30 border-l-2 border-red-500 p-2 text-red-300">
                <span className="font-bold text-red-400 tracking-wider mr-2">STRIKE:</span>
                <span className="line-through opacity-85">&ldquo;{strikeText}&rdquo;</span>
              </div>
            ) : null}

            {insertText ? (
              <div className="bg-emerald-950/30 border-l-2 border-emerald-500 p-2 text-emerald-200">
                <span className="font-bold text-emerald-400 tracking-wider mr-2">INSERT:</span>
                <span>&ldquo;{insertText}&rdquo;</span>
              </div>
            ) : (
              <div className="text-slate-300 whitespace-pre-line p-2">{clause.recommended_redline}</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
