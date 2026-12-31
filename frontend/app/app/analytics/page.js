"use client";

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { SlidersHorizontal } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney, parseMajorToMinor } from "@/lib/money";
import StatusBadge from "@/components/ui/StatusBadge";

export default function AnalyticsPage() {
  const { activeBusiness, activeBusinessId, refreshTick, triggerRefresh, showToast } = useApp();
  const [cashFlow, setCashFlow] = useState(null);
  const [profit, setProfit] = useState(null);
  const [wc, setWc] = useState(null);
  const [credit, setCredit] = useState(null);
  const [days, setDays] = useState(14);
  const [savingPolicy, setSavingPolicy] = useState(false);

  const [policyForm, setPolicyForm] = useState({
    awc_receivable_eligibility_pct: 50,
    awc_payable_window_days: 7,
    awc_protected_reserve_pct: 10,
    awc_protected_reserve_major: "0",
  });

  useEffect(() => {
    if (!activeBusinessId) return;
    let alive = true;
    async function load() {
      const [cf, pr, w, cr] = await Promise.all([
        apiRequest(`/businesses/${activeBusinessId}/analytics/cash-flow?days=${days}`),
        apiRequest(`/businesses/${activeBusinessId}/analytics/profitability`),
        apiRequest(`/businesses/${activeBusinessId}/analytics/working-capital`),
        apiRequest(`/businesses/${activeBusinessId}/analytics/credit-risk`),
      ]);
      if (!alive) return;
      setCashFlow(cf);
      setProfit(pr);
      setWc(w);
      setCredit(cr);
      if (w?.policy) {
        setPolicyForm({
          awc_receivable_eligibility_pct: w.policy.receivable_eligibility_pct,
          awc_payable_window_days: w.policy.payable_window_days,
          awc_protected_reserve_pct: w.policy.protected_reserve_pct,
          awc_protected_reserve_major: String((w.policy.protected_reserve_minor || 0) / 100),
        });
      }
    }
    load();
    return () => { alive = false; };
  }, [activeBusinessId, days, refreshTick]);

  const curr = activeBusiness?.currency || "KES";

  const chartData = (cashFlow?.series || []).map((pt) => ({
    label: pt.label,
    "Money In": Math.round(pt.inflow_minor / 100),
    "Money Spent": Math.round(pt.outflow_minor / 100),
    "Personal Withdrawals": Math.round(pt.withdrawals_minor / 100),
  }));

  const agingData = credit
    ? [
        { bucket: "On Time", amount: Math.round(credit.aging_buckets_minor.current / 100) },
        { bucket: "1–7d Overdue", amount: Math.round(credit.aging_buckets_minor.overdue_1_7 / 100) },
        { bucket: "8–30d Overdue", amount: Math.round(credit.aging_buckets_minor.overdue_8_30 / 100) },
        { bucket: "31+d Overdue", amount: Math.round(credit.aging_buckets_minor.overdue_31_plus / 100) },
      ]
    : [];

  async function handleSavePolicy(e) {
    e.preventDefault();
    setSavingPolicy(true);
    try {
      await apiRequest(`/businesses/${activeBusinessId}`, {
        method: "PATCH",
        body: {
          awc_receivable_eligibility_pct: parseInt(policyForm.awc_receivable_eligibility_pct, 10),
          awc_payable_window_days: parseInt(policyForm.awc_payable_window_days, 10),
          awc_protected_reserve_pct: parseInt(policyForm.awc_protected_reserve_pct, 10),
          awc_protected_reserve_minor: parseMajorToMinor(policyForm.awc_protected_reserve_major),
        },
      });
      triggerRefresh();
      showToast("Working capital protection policy updated.");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setSavingPolicy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-ink">Business Analytics</h1>
          <p className="text-sm text-stone-500">
            Visual cash-flow trends, product margins, customer debt aging, and working-capital reserve controls.
          </p>
        </div>
        <div className="inline-flex rounded-xl border border-stone-200 bg-white p-1">
          {[7, 14, 30].map((d) => (
            <button
              key={d}
              type="button"
              onClick={() => setDays(d)}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold ${days === d ? "bg-forest text-white" : "text-stone-600"}`}
            >
              Last {d} Days
            </button>
          ))}
        </div>
      </div>

      {/* Cash-Flow Trends Chart */}
      <div className="card p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-ink">Daily Cash Flow ({days} Days)</h2>
            <p className="text-xs text-stone-500">Money received vs. shop spending vs. personal withdrawals ({curr}).</p>
          </div>
          {cashFlow && (
            <div className="flex flex-wrap gap-4 text-xs">
              <span>Inflow: <strong className="text-emerald-700 tabular-nums">{formatMoney(cashFlow.totals.inflow_minor, curr)}</strong></span>
              <span>Outflow: <strong className="text-ink tabular-nums">{formatMoney(cashFlow.totals.outflow_minor, curr)}</strong></span>
              <span>Personal: <strong className="text-amber-800 tabular-nums">{formatMoney(cashFlow.totals.withdrawals_minor, curr)}</strong></span>
            </div>
          )}
        </div>
        <div className="mt-5 h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E7E5E4" />
              <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#57534E" }} />
              <YAxis tick={{ fontSize: 11, fill: "#57534E" }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Bar dataKey="Money In" fill="#1F513F" radius={[6, 6, 0, 0]} />
              <Bar dataKey="Money Spent" fill="#78716C" radius={[6, 6, 0, 0]} />
              <Bar dataKey="Personal Withdrawals" fill="#D97706" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Product Margins + Credit Aging */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div className="card p-6 lg:col-span-7">
          <h2 className="text-base font-bold text-ink">Product Profitability Leaderboard (30 Days)</h2>
          <p className="text-xs text-stone-500">Which items actually earn the most profit after cost of goods.</p>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-stone-200 text-xs uppercase text-stone-500">
                <tr>
                  <th className="pb-2">Product</th>
                  <th className="pb-2 text-right">Sold</th>
                  <th className="pb-2 text-right">Revenue</th>
                  <th className="pb-2 text-right">Gross Profit</th>
                  <th className="pb-2 text-right">Margin</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {(profit?.product_profitability || []).length === 0 ? (
                  <tr><td colSpan={5} className="py-6 text-center text-stone-500">Record sales linked to products to rank profitability.</td></tr>
                ) : (
                  profit.product_profitability.map((p) => (
                    <tr key={p.product_id}>
                      <td className="py-2.5 font-semibold text-ink">{p.product_name}</td>
                      <td className="py-2.5 text-right tabular-nums">{p.units_sold}</td>
                      <td className="py-2.5 text-right tabular-nums">{formatMoney(p.revenue_minor, curr)}</td>
                      <td className="py-2.5 text-right font-bold text-emerald-700 tabular-nums">{formatMoney(p.gross_profit_minor, curr)}</td>
                      <td className="py-2.5 text-right text-xs font-bold text-forest tabular-nums">{p.margin_pct}%</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card p-6 lg:col-span-5">
          <h2 className="text-base font-bold text-ink">Customer Credit Aging</h2>
          <p className="text-xs text-stone-500">{credit?.policy_note}</p>
          <div className="mt-4 h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={agingData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E7E5E4" />
                <XAxis dataKey="bucket" tick={{ fontSize: 10, fill: "#57534E" }} />
                <YAxis tick={{ fontSize: 10, fill: "#57534E" }} />
                <Tooltip />
                <Bar dataKey="amount" name={`Owed (${curr})`} fill="#B91C1C" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          {credit?.debtors?.slice(0, 3).map((d) => (
            <div key={d.customer_id} className="mt-2.5 flex items-center justify-between rounded-xl bg-paper px-3 py-2 text-xs">
              <div>
                <div className="font-bold text-ink">{d.customer_name}</div>
                <div className="text-stone-500">{d.explanation}</div>
              </div>
              <StatusBadge status={d.collection_priority} />
            </div>
          ))}
        </div>
      </div>

      {/* Working Capital Policy Controls */}
      {wc && (
        <div className="card p-6">
          <div className="flex items-center gap-2">
            <SlidersHorizontal className="h-4 w-4 text-forest" />
            <h2 className="text-base font-bold text-ink">Working-Capital Safety Rules</h2>
          </div>
          <p className="mt-1 text-xs text-stone-500">{wc.formula_explanation}</p>

          <form onSubmit={handleSavePolicy} className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="label-text">Current Credit Counted (%)</label>
              <input
                type="number"
                min="0"
                max="100"
                value={policyForm.awc_receivable_eligibility_pct}
                onChange={(e) => setPolicyForm({ ...policyForm, awc_receivable_eligibility_pct: e.target.value })}
                className="input-field tabular-nums"
              />
              <p className="mt-1 text-[11px] text-stone-500">0% = strictest (cash only). Overdue debts are always excluded.</p>
            </div>
            <div>
              <label className="label-text">Supplier Bills Window (Days)</label>
              <input
                type="number"
                min="1"
                max="90"
                value={policyForm.awc_payable_window_days}
                onChange={(e) => setPolicyForm({ ...policyForm, awc_payable_window_days: e.target.value })}
                className="input-field tabular-nums"
              />
              <p className="mt-1 text-[11px] text-stone-500">Deducts supplier bills due within this window.</p>
            </div>
            <div>
              <label className="label-text">Cash Safety Buffer (%)</label>
              <input
                type="number"
                min="0"
                max="90"
                value={policyForm.awc_protected_reserve_pct}
                onChange={(e) => setPolicyForm({ ...policyForm, awc_protected_reserve_pct: e.target.value })}
                className="input-field tabular-nums"
              />
              <p className="mt-1 text-[11px] text-stone-500">Percent of cash held back for emergencies.</p>
            </div>
            <div>
              <label className="label-text">Fixed Protected Reserve ({curr})</label>
              <input
                type="number"
                min="0"
                step="100"
                value={policyForm.awc_protected_reserve_major}
                onChange={(e) => setPolicyForm({ ...policyForm, awc_protected_reserve_major: e.target.value })}
                className="input-field tabular-nums"
              />
              <p className="mt-1 text-[11px] text-stone-500">e.g. Monthly shop rent or salaries set aside.</p>
            </div>
            <div className="sm:col-span-2 lg:col-span-4 flex flex-wrap items-center justify-between gap-3 border-t border-stone-200 pt-4">
              <div className="text-sm font-semibold text-ink">
                Resulting Safe-to-Spend Restocking Budget:{" "}
                <span className="text-lg font-extrabold text-forest tabular-nums">
                  {formatMoney(wc.safe_to_spend_on_stock_minor, curr)}
                </span>
              </div>
              {["owner", "manager"].includes(activeBusiness?.role) && (
                <button type="submit" disabled={savingPolicy} className="btn-primary">
                  {savingPolicy ? "Saving..." : "Update Safety Rules"}
                </button>
              )}
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
