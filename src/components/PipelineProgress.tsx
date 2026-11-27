import React from 'react';
import { Database, ShieldAlert, FileSignature, CheckCircle2, Loader2 } from 'lucide-react';

interface PipelineProgressProps {
  stage: 0 | 1 | 2 | 3; // 0=idle, 1=ingesting/FAISS, 2=risk & gap audit, 3=redlines & brief complete
  isProcessing: boolean;
}

export const PipelineProgress: React.FC<PipelineProgressProps> = ({ stage, isProcessing }) => {
  const steps = [
    {
      id: 1,
      title: 'Stage 1: Contract Ingestion & FAISS Indexing',
      subtitle: 'pypdf text extraction + FAISS semantic chunk vectorization',
      icon: Database,
    },
    {
      id: 2,
      title: 'Stage 2: Red-Flag & Scope Gap Identification',
      subtitle: 'Liquidated damages, pay-when-paid, indemnity & omission heuristics',
      icon: ShieldAlert,
    },
    {
      id: 3,
      title: 'Stage 3: Plain-English Redlines & Brief Generation',
      subtitle: 'Contractual strike-through markups + executive brief ready for Resend',
      icon: FileSignature,
    },
  ];

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-lg p-5 shadow-lg">
      <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-4">
        <div className="flex items-center gap-2">
          <span className="w-2.5 h-2.5 rounded-full bg-amber-500 animate-pulse" />
          <h3 className="text-xs uppercase font-mono tracking-widest text-slate-300 font-bold">
            3-Stage Commercial Audit Pipeline (Vercel Serverless + FAISS)
          </h3>
        </div>
        <span className="text-xs font-mono text-slate-400">
          {isProcessing ? 'AUDIT IN PROGRESS' : stage === 3 ? 'PIPELINE COMPLETE' : 'STANDBY READY'}
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {steps.map((step) => {
          const isDone = stage > step.id || (stage === 3 && !isProcessing);
          const isCurrent = stage === step.id && isProcessing;
          const isPending = stage < step.id;
          const Icon = step.icon;

          return (
            <div
              key={step.id}
              className={`p-3.5 rounded border transition-all ${
                isDone
                  ? 'bg-emerald-950/20 border-emerald-600/60 text-slate-200'
                  : isCurrent
                  ? 'bg-amber-950/30 border-amber-500 text-amber-100 shadow-md ring-1 ring-amber-500/40'
                  : 'bg-slate-950/40 border-slate-800/80 text-slate-500'
              }`}
            >
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2">
                  <div
                    className={`w-7 h-7 rounded flex items-center justify-center font-mono text-xs font-bold ${
                      isDone
                        ? 'bg-emerald-900 text-emerald-200'
                        : isCurrent
                        ? 'bg-amber-600 text-white animate-pulse'
                        : 'bg-slate-800 text-slate-400'
                    }`}
                  >
                    {isCurrent ? <Loader2 className="w-4 h-4 animate-spin" /> : isDone ? <CheckCircle2 className="w-4 h-4 text-emerald-400" /> : step.id}
                  </div>
                  <Icon className={`w-4 h-4 ${isDone ? 'text-emerald-400' : isCurrent ? 'text-amber-400' : 'text-slate-600'}`} />
                </div>
                <span className="font-mono text-[10px] tracking-wider uppercase font-semibold">
                  {isDone ? 'COMPLETE' : isCurrent ? 'RUNNING' : 'QUEUED'}
                </span>
              </div>
              <div className="font-semibold text-xs text-slate-200 mb-1">{step.title}</div>
              <div className="text-[11px] text-slate-400 leading-snug">{step.subtitle}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
