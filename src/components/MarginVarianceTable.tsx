import React, { useState } from 'react';
import { TenderLineItem, MarginCheckResult, EvaluatedLineItem } from '@/lib/types';
import { Database, AlertTriangle, TrendingDown, TrendingUp, CheckCircle, RefreshCw, Plus, Trash2, ArrowUpRight } from 'lucide-react';

interface MarginVarianceTableProps {
  initialItems: TenderLineItem[];
  onRunMarginAudit?: (items: TenderLineItem[]) => Promise<MarginCheckResult | null>;
  marginResult: MarginCheckResult | null;
  isLoading: boolean;
}

export const MarginVarianceTable: React.FC<MarginVarianceTableProps> = ({
  initialItems,
  onRunMarginAudit,
  marginResult,
  isLoading,
}) => {
  const [items, setItems] = useState<TenderLineItem[]>(initialItems);
  const [activeTab, setActiveTab] = useState<'ALL' | 'UNDERPRICED'>('ALL');

  const handleRateChange = (index: number, newRate: number) => {
    const updated = [...items];
    updated[index] = { ...updated[index], tender_unit_rate: newRate };
    setItems(updated);
  };

  const handleQtyChange = (index: number, newQty: number) => {
    const updated = [...items];
    updated[index] = { ...updated[index], estimated_quantity: newQty };
    setItems(updated);
  };

  const handleAddRow = () => {
    const newItem: TenderLineItem = {
      item_code: 'COMM-CUSTOM-01',
      trade_discipline: 'Commercial Electrical',
      scope_description: 'Utility Service Conduit & Grounding Ring',
      unit_of_measure: 'linear_ft',
      estimated_quantity: 1200,
      tender_unit_rate: 32.00,
    };
    setItems([...items, newItem]);
  };

  const handleRemoveRow = (index: number) => {
    setItems(items.filter((_, i) => i !== index));
  };

  const displayedEvaluatedItems = marginResult?.evaluated_items
    ? activeTab === 'UNDERPRICED'
      ? marginResult.evaluated_items.filter(
          (i) => i.risk_classification === 'CRITICAL_DEFICIT' || i.risk_classification === 'MARGIN_COMPRESSION'
        )
      : marginResult.evaluated_items
    : [];

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-lg overflow-hidden shadow-lg">
      {/* Header */}
      <div className="bg-slate-950 p-4 border-b border-slate-800 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded bg-amber-500/10 border border-amber-500/30 text-amber-400">
            <Database className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
              Subcontract Tender Margin & Rate Card Variance Matrix
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
                DuckDB Ephemeral Engine (/tmp)
              </span>
            </h3>
            <p className="text-xs text-slate-400">
              Cross-references tender unit rates against trade baseline cost metrics to expose underpriced scopes.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {onRunMarginAudit && (
            <button
              onClick={() => onRunMarginAudit(items)}
              disabled={isLoading}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-amber-600 hover:bg-amber-500 text-slate-950 font-bold text-xs font-mono transition-all disabled:opacity-50 shadow-sm"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
              {isLoading ? 'CALCULATING IN DUCKDB...' : 'EXECUTE MARGIN AUDIT'}
            </button>
          )}
        </div>
      </div>

      {/* KPI Cards */}
      {marginResult && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 p-4 bg-slate-950/60 border-b border-slate-800">
          <div className="p-3 rounded bg-slate-900 border border-slate-800">
            <div className="text-[11px] font-mono uppercase text-slate-400">Total Tender Contract Sum</div>
            <div className="text-lg font-mono font-bold text-slate-100 mt-1">
              ${marginResult.total_tender_contract_value.toLocaleString('en-US', { minimumFractionDigits: 2 })}
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">{marginResult.items_analyzed_count} line items evaluated</div>
          </div>

          <div className="p-3 rounded bg-slate-900 border border-slate-800">
            <div className="text-[11px] font-mono uppercase text-slate-400">Baseline Cost Requirement</div>
            <div className="text-lg font-mono font-bold text-slate-300 mt-1">
              ${marginResult.total_baseline_cost_requirement.toLocaleString('en-US', { minimumFractionDigits: 2 })}
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">Based on DuckDB historical trade cards</div>
          </div>

          <div className="p-3 rounded bg-slate-900 border border-slate-800">
            <div className="text-[11px] font-mono uppercase text-slate-400">Net Margin Variance</div>
            <div
              className={`text-lg font-mono font-bold mt-1 ${
                marginResult.net_margin_variance_amount < 0 ? 'text-red-400' : 'text-emerald-400'
              }`}
            >
              {marginResult.net_margin_variance_amount < 0 ? '-' : '+'}
              ${Math.abs(marginResult.net_margin_variance_amount).toLocaleString('en-US', { minimumFractionDigits: 2 })}
              <span className="text-xs ml-1 font-normal opacity-90">
                ({marginResult.net_margin_variance_percentage.toFixed(1)}%)
              </span>
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">Gross projected profitability impact</div>
          </div>

          <div className="p-3 rounded bg-slate-900 border border-slate-800 flex flex-col justify-between">
            <div className="text-[11px] font-mono uppercase text-slate-400">Tender Margin Status</div>
            <div className="flex items-center gap-2 mt-1">
              <span
                className={`px-2 py-0.5 rounded text-xs font-mono font-bold uppercase tracking-wider ${
                  marginResult.overall_tender_margin_health === 'AT_RISK'
                    ? 'bg-red-950 text-red-300 border border-red-600'
                    : marginResult.overall_tender_margin_health === 'COMPRESSED'
                    ? 'bg-amber-950 text-amber-300 border border-amber-600'
                    : 'bg-emerald-950 text-emerald-300 border border-emerald-600'
                }`}
              >
                {marginResult.overall_tender_margin_health === 'AT_RISK'
                  ? 'CRITICAL DEFICIT'
                  : marginResult.overall_tender_margin_health === 'COMPRESSED'
                  ? 'MARGIN COMPRESSED'
                  : 'COMMERCIALLY SOUND'}
              </span>
            </div>
            <div className="text-[10px] text-red-400 mt-0.5 font-mono">
              {marginResult.underpriced_items_count} underpriced scope items flagged
            </div>
          </div>
        </div>
      )}

      {/* Filter Tabs & Add Button */}
      <div className="px-4 py-2 bg-slate-950 border-b border-slate-800 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setActiveTab('ALL')}
            className={`px-2.5 py-1 text-xs font-mono rounded transition-colors ${
              activeTab === 'ALL'
                ? 'bg-slate-800 text-amber-400 font-bold border border-slate-700'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            ALL ITEMS ({items.length})
          </button>
          <button
            onClick={() => setActiveTab('UNDERPRICED')}
            className={`px-2.5 py-1 text-xs font-mono rounded transition-colors ${
              activeTab === 'UNDERPRICED'
                ? 'bg-red-950/80 text-red-300 font-bold border border-red-700'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            UNDERPRICED ONLY ({marginResult?.underpriced_items_count ?? 0})
          </button>
        </div>

        <button
          onClick={handleAddRow}
          className="inline-flex items-center gap-1 text-xs font-mono text-slate-300 hover:text-white px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700"
        >
          <Plus className="w-3.5 h-3.5" />
          ADD LINE ITEM
        </button>
      </div>

      {/* Table */}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-950 text-slate-400 uppercase font-mono text-[11px] border-b border-slate-800">
            <tr>
              <th className="py-2.5 px-3">Item / Code</th>
              <th className="py-2.5 px-3">Trade & Scope</th>
              <th className="py-2.5 px-3 text-right">Quantity</th>
              <th className="py-2.5 px-3 text-right">Tender Rate ($)</th>
              <th className="py-2.5 px-3 text-right">DuckDB Baseline</th>
              <th className="py-2.5 px-3 text-right">Variance</th>
              <th className="py-2.5 px-3 text-right">Shortfall Risk</th>
              <th className="py-2.5 px-3 text-center">Classification</th>
              <th className="py-2.5 px-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60 font-mono">
            {displayedEvaluatedItems.length > 0
              ? displayedEvaluatedItems.map((item, idx) => {
                  const isLoss = item.variance_percentage < -5;
                  return (
                    <tr key={idx} className="hover:bg-slate-800/40 transition-colors">
                      <td className="py-3 px-3">
                        <span className="font-bold text-amber-400">{item.item_code || `ITEM-${idx + 1}`}</span>
                      </td>
                      <td className="py-3 px-3 font-sans">
                        <div className="font-semibold text-slate-200 text-xs">{item.scope_description}</div>
                        <div className="text-[11px] text-slate-400 font-mono">{item.trade_discipline}</div>
                        <div className="text-[10px] text-amber-300/80 mt-1 font-sans">{item.procurement_recommendation}</div>
                      </td>
                      <td className="py-3 px-3 text-right text-slate-300">
                        {item.estimated_quantity.toLocaleString()} {item.unit_of_measure}
                      </td>
                      <td className="py-3 px-3 text-right">
                        <span className="font-bold text-slate-100">${item.tender_unit_rate.toFixed(2)}</span>
                      </td>
                      <td className="py-3 px-3 text-right text-slate-400">
                        ${item.baseline_cost_rate.toFixed(2)}
                        <span className="text-[10px] block text-slate-400">Min: ${item.minimum_acceptable_rate.toFixed(2)}</span>
                      </td>
                      <td className="py-3 px-3 text-right">
                        <span
                          className={`font-bold ${
                            item.variance_percentage < -15
                              ? 'text-red-400'
                              : item.variance_percentage < 0
                              ? 'text-amber-400'
                              : 'text-emerald-400'
                          }`}
                        >
                          {item.variance_percentage > 0 ? '+' : ''}
                          {item.variance_percentage.toFixed(1)}%
                        </span>
                      </td>
                      <td className="py-3 px-3 text-right">
                        {item.margin_exposure_shortfall > 0 ? (
                          <span className="font-bold text-red-400">
                            -${item.margin_exposure_shortfall.toLocaleString('en-US', { minimumFractionDigits: 2 })}
                          </span>
                        ) : (
                          <span className="text-emerald-400 font-bold">$0.00</span>
                        )}
                      </td>
                      <td className="py-3 px-3 text-center">
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                            item.risk_classification === 'CRITICAL_DEFICIT'
                              ? 'bg-red-950 text-red-300 border border-red-600'
                              : item.risk_classification === 'MARGIN_COMPRESSION'
                              ? 'bg-amber-950 text-amber-300 border border-amber-600'
                              : 'bg-emerald-950 text-emerald-300 border border-emerald-600'
                          }`}
                        >
                          {item.risk_classification.replace(/_/g, ' ')}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-center">
                        <button
                          onClick={() => handleRemoveRow(idx)}
                          className="text-slate-500 hover:text-red-400 p-1"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  );
                })
              : items.map((item, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/40 transition-colors">
                    <td className="py-3 px-3 font-bold text-amber-400">{item.item_code || `ITEM-${idx + 1}`}</td>
                    <td className="py-3 px-3 font-sans">
                      <div className="font-semibold text-slate-200 text-xs">{item.scope_description}</div>
                      <div className="text-[11px] text-slate-400 font-mono">{item.trade_discipline}</div>
                    </td>
                    <td className="py-3 px-3 text-right">
                      <input
                        type="number"
                        value={item.estimated_quantity}
                        onChange={(e) => handleQtyChange(idx, parseFloat(e.target.value) || 0)}
                        className="w-24 px-1.5 py-0.5 rounded bg-slate-950 border border-slate-700 text-right text-slate-200 text-xs"
                      />
                      <span className="text-[10px] text-slate-400 block">{item.unit_of_measure}</span>
                    </td>
                    <td className="py-3 px-3 text-right">
                      <div className="flex items-center justify-end gap-1">
                        <span className="text-slate-400">$</span>
                        <input
                          type="number"
                          step="0.01"
                          value={item.tender_unit_rate}
                          onChange={(e) => handleRateChange(idx, parseFloat(e.target.value) || 0)}
                          className="w-20 px-1.5 py-0.5 rounded bg-slate-950 border border-slate-700 text-right text-slate-100 font-bold text-xs"
                        />
                      </div>
                    </td>
                    <td className="py-3 px-3 text-right text-slate-400">Click Audit to query DuckDB</td>
                    <td className="py-3 px-3 text-right text-slate-400">--</td>
                    <td className="py-3 px-3 text-right text-slate-400">--</td>
                    <td className="py-3 px-3 text-center">
                      <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-400 text-[10px]">PENDING</span>
                    </td>
                    <td className="py-3 px-3 text-center">
                      <button
                        onClick={() => handleRemoveRow(idx)}
                        className="text-slate-500 hover:text-red-400 p-1"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
          </tbody>
        </table>
      </div>

      {/* Commercial Recommendations Footer */}
      {marginResult?.commercial_recommendations && (
        <div className="p-4 bg-slate-950 border-t border-slate-800">
          <div className="text-xs font-mono uppercase text-amber-400 font-bold mb-2 flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4 text-amber-400" />
            Commercial Margin Recommendations:
          </div>
          <ul className="space-y-1.5 text-xs text-slate-300">
            {marginResult.commercial_recommendations.map((rec, i) => (
              <li key={i} className="flex items-start gap-2">
                <span className="text-amber-500 font-bold">•</span>
                <span>{rec}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};
