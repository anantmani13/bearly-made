import { useState, useEffect } from 'react';
import { Wallet, Scale, AlertTriangle, Lock } from 'lucide-react';
import { api } from '../api';

export default function BudgetTab({ role, userId }) {
  const [data, setData] = useState(null);

  useEffect(() => {
    api.getBudget(role, userId).then(setData).catch(() => {});
  }, [role, userId]);

  if (!data) return <div className="text-sm text-slate-400">Loading financial overview...</div>;

  const { budget, vendors, conflicts } = data;
  const maxAmt = Math.max(...(budget.items || []).map((i) => i['Amount (INR)']), 1);

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-5">
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <Wallet className="w-5 h-5 text-indigo-400" />
          Spend & Budget Tracker
        </h2>

        {budget.restricted ? (
          <div className="flex items-center gap-3 rounded-lg border border-amber-800/60 bg-amber-950/20 p-4 text-amber-200 text-sm">
            <Lock className="w-5 h-5 shrink-0" />
            Financial and procurement figures are hidden for Student accounts.
          </div>
        ) : (
          <>
            <div className="grid sm:grid-cols-3 gap-4">
              <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-4">
                <div className="text-xs text-slate-400">Total Approved / Spent</div>
                <div className="text-2xl font-bold text-emerald-400 mt-1">
                  ₹{Number(budget.total_committed || 0).toLocaleString('en-IN')}
                </div>
              </div>
              <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-4">
                <div className="text-xs text-slate-400">Planned Budget Allocations</div>
                <div className="text-2xl font-bold text-indigo-400 mt-1">
                  ₹{Number(budget.total_planned || 0).toLocaleString('en-IN')}
                </div>
              </div>
              <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-4">
                <div className="text-xs text-slate-400">Financial Items</div>
                <div className="text-2xl font-bold text-white mt-1">{budget.items?.length || 0}</div>
              </div>
            </div>

            {budget.items?.length > 0 ? (
              <div className="space-y-3">
                <h3 className="text-sm font-semibold text-slate-300">Spend Breakdown by Item</h3>
                <div className="space-y-2.5">
                  {budget.items.map((item, idx) => (
                    <div key={idx} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="font-medium text-slate-200">{item['Item / Topic']}</span>
                        <span className="text-indigo-300 font-semibold">{item['Formatted Amount']}</span>
                      </div>
                      <div className="h-2.5 w-full rounded-full bg-slate-950 overflow-hidden">
                        <div
                          className="h-full rounded-full bg-indigo-500"
                          style={{ width: `${Math.max(4, (item['Amount (INR)'] / maxAmt) * 100)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <p className="text-sm text-slate-400">No financial figures detected in this mailbox yet.</p>
            )}
          </>
        )}
      </div>

      {vendors?.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
          <h3 className="font-semibold text-white flex items-center gap-2">
            <Scale className="w-5 h-5 text-indigo-400" />
            Side-by-Side Vendor Quote Comparator
          </h3>
          {vendors.map((vc, idx) => (
            <div key={idx} className="rounded-lg border border-slate-800 bg-slate-950/50 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-white">{vc.procurement_item}</span>
                <span className="text-xs px-2.5 py-1 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                  Winner: {vc.winning_vendor}
                </span>
              </div>
              <p className="text-xs text-emerald-200 bg-emerald-950/30 border border-emerald-900/50 rounded p-2.5">
                {vc.selection_reason}
              </p>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2 pr-3">Vendor</th>
                      <th className="py-2 pr-3">Quoted Price</th>
                      <th className="py-2 pr-3">Technical Compliance</th>
                      <th className="py-2 pr-3">Delivery</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {vc.quotes.map((q, qi) => (
                      <tr key={qi}>
                        <td className="py-2 pr-3 font-medium text-slate-100">{q.Vendor}</td>
                        <td className="py-2 pr-3 text-slate-300">{q['Quoted Price']}</td>
                        <td className="py-2 pr-3 text-slate-300">{q['Technical Compliance']}</td>
                        <td className="py-2 pr-3 text-slate-300">{q.Delivery}</td>
                        <td className="py-2 text-slate-200">{q.Status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </div>
      )}

      {conflicts?.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
          <h3 className="font-semibold text-white flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-amber-400" />
            Automatic Conflict & Guardrail Detector
          </h3>
          <div className="grid md:grid-cols-2 gap-4">
            {conflicts.map((c, idx) => (
              <div key={idx} className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 space-y-2">
                <div className="font-semibold text-sm text-white">{c.title}</div>
                <div className="text-xs text-slate-300"><strong>Issue:</strong> {c.issue}</div>
                <div className="text-xs text-emerald-300"><strong>Resolution:</strong> {c.resolution}</div>
                <div className="text-[11px] text-slate-500">Handled by {c.resolved_by} • {c.date}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
