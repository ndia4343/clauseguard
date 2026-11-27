import React from 'react';
import { RiskSeverity } from '@/lib/types';
import { AlertOctagon, AlertTriangle, Info, CheckCircle2 } from 'lucide-react';

interface RiskBadgeProps {
  severity: RiskSeverity;
  size?: 'sm' | 'md' | 'lg';
}

export const RiskBadge: React.FC<RiskBadgeProps> = ({ severity, size = 'md' }) => {
  const configs = {
    CRITICAL: {
      bg: 'bg-red-950/80 border-red-600 text-red-200',
      icon: AlertOctagon,
      label: 'CRITICAL HAZARD',
      dot: 'bg-red-500 animate-pulse'
    },
    HIGH: {
      bg: 'bg-amber-950/80 border-amber-600 text-amber-200',
      icon: AlertTriangle,
      label: 'HIGH RISK',
      dot: 'bg-amber-500'
    },
    MODERATE: {
      bg: 'bg-yellow-950/80 border-yellow-600 text-yellow-200',
      icon: Info,
      label: 'MODERATE RISK',
      dot: 'bg-yellow-400'
    },
    LOW: {
      bg: 'bg-emerald-950/80 border-emerald-600 text-emerald-200',
      icon: CheckCircle2,
      label: 'ACCEPTABLE',
      dot: 'bg-emerald-400'
    }
  };

  const current = configs[severity] || configs.MODERATE;
  const Icon = current.icon;

  const sizeClasses = {
    sm: 'text-xs px-2 py-0.5 gap-1',
    md: 'text-xs px-2.5 py-1 gap-1.5 font-semibold tracking-wider',
    lg: 'text-sm px-3.5 py-1.5 gap-2 font-bold tracking-wider'
  };

  return (
    <span className={`inline-flex items-center rounded-sm border uppercase font-mono ${current.bg} ${sizeClasses[size]}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${current.dot}`} />
      <Icon className={size === 'sm' ? 'w-3 h-3' : size === 'lg' ? 'w-4 h-4' : 'w-3.5 h-3.5'} />
      {current.label}
    </span>
  );
};

export const CommercialGradeBadge: React.FC<{ grade: string }> = ({ grade }) => {
  const isDanger = grade.includes('D') || grade.includes('F') || grade.includes('CRITICAL');
  const isWarning = grade.includes('C');
  
  return (
    <div className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-sm border font-mono font-bold text-xs tracking-wider uppercase ${
      isDanger 
        ? 'bg-red-950/90 border-red-500 text-red-300' 
        : isWarning 
          ? 'bg-amber-950/90 border-amber-500 text-amber-300' 
          : 'bg-emerald-950/90 border-emerald-500 text-emerald-300'
    }`}>
      <span className="text-slate-400 font-normal">COMMERCIAL GRADE:</span>
      <span className="text-sm underline underline-offset-2">{grade}</span>
    </div>
  );
};
