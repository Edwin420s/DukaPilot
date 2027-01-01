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
import {
  Activity,
  BarChart2,
  CheckCircle2,
  Clock,
  RefreshCw,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  TrendingUp,
  Users,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney, parseMajorToMinor } from "@/lib/money";
import StatusBadge from "@/components/ui/StatusBadge";
import HealthScoreRing from "@/components/ui/HealthScoreRing";
import CashTrajectoryChart from "@/components/ui/CashTrajectoryChart";

const QUADRANT_FILTERS = [
  { id: "all", label: "All Products" },
  { id: "star", label: "Top Cash Makers" },
  { id: "steady_mover", label: "High-Volume" },
  { id: "high_margin_niche", label: "High-Margin Niche" },
  { id: "slow_capital_trap", label: "Slow Capital Traps" },
];

export default function AnalyticsPage() {
  const { activeBusiness, activeBusinessId, loadSession, refreshTick, triggerRefresh, showToast, lang } = useApp();
  const [cashFlow, setCashFlow] = useState(null);
  const [profit, setProfit] = useState(null);
  const [wc, setWc] = useState(null);
  const [credit, setCredit] = useState(null);
  const [story, setStory] = useState(null);
  const [backtest, setBacktest] = useState(null);
  const [benchmarks, setBenchmarks] = useState(null);
  const [togglingBench, setTogglingBench] = useState(false);
  const [simForecast, setSimForecast] = useState(null);
  const [days, setDays] = useState(14);
  const [quadrantFilter, setQuadrantFilter] = useState("all");
  const [savingPolicy, setSavingPolicy] = useState(false);

  // What-If Simulator inputs (major units KES)
  const [simSpendKes, setSimSpendKes] = useState(0);
  const [simCollectKes, setSimCollectKes] = useState(0);
  const [simulating, setSimulating] = useState(false);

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
      const [cf, pr, w, cr, st, bt, bm] = await Promise.all([
        apiRequest(`/businesses/${activeBusinessId}/analytics/cash-flow?days=${days}`),
        apiRequest(`/businesses/${activeBusinessId}/analytics/profitability`),
        apiRequest(`/businesses/${activeBusinessId}/analytics/working-capital`),
        apiRequest(`/businesses/${activeBusinessId}/analytics/credit-risk`),
        apiRequest(`/businesses/${activeBusinessId}/intelligence/story?language=${lang}&horizon_days=14`).catch(() => null),
        apiRequest(`/businesses/${activeBusinessId}/intelligence/backtest?lookback_days=30`).catch(() => null),
        apiRequest(`/businesses/${activeBusinessId}/intelligence/benchmarks`).catch(() => null),
      ]);
      if (!alive) return;
      setCashFlow(cf);
      setProfit(pr);
      setWc(w);
      setCredit(cr);
      setStory(st);
      setBacktest(bt);
      setBenchmarks(bm);
      setSimForecast(st?.cash_forecast || null);
      setSimSpendKes(0);
      setSimCollectKes(0);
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
  }, [activeBusinessId, days, refreshTick, lang]);

  // Run real server-side What-If cash simulation whenever user adjusts scenario sliders
  async function runSimulation(nextSpendKes, nextCollectKes) {
    if (!activeBusinessId) return;
    setSimulating(true);
    try {
      const res = await apiRequest(`/businesses/${activeBusinessId}/intelligence/simulate`, {
        method: "POST",
        body: {
          horizon_days: 14,
          planned_stock_spend_minor: Math.round(nextSpendKes * 100),
          expected_credit_collected_minor: Math.round(nextCollectKes * 100),
        },
      });
      setSimForecast(res);
    } catch {
      // keep last forecast cleanly
    } finally {
      setSimulating(false);
    }
  }

  const curr = activeBusiness?.currency || "KES";
  const health = story?.health;
  const prodIntel = story?.product_intelligence;
  const anomalies = story?.anomalies || [];
  const customerScores = story?.customer_scores || [];

  const filteredProducts = (prodIntel?.items || []).filter(
    (item) => quadrantFilter === "all" || item.quadrant === quadrantFilter
  );

  const maxSpendSlider = wc
    ? Math.max(10000, Math.round(Math.max(wc.available_cash_minor, 1500000) / 100))
    : 50000;
  const maxCollectSlider = wc
    ? Math.max(2000, Math.round((wc.total_receivables_minor || 500000) / 100))
    : 20000;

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

  async function handleToggleBenchmarkOptIn(nextOptIn) {
    if (!activeBusinessId) return;
    setTogglingBench(true);
    try {
      await apiRequest(`/businesses/${activeBusinessId}`, {
        method: "PATCH",
        body: { benchmark_opt_in: nextOptIn },
      });
      await loadSession();
      const bm = await apiRequest(`/businesses/${activeBusinessId}/intelligence/benchmarks`);
      setBenchmarks(bm);
      showToast(nextOptIn ? "Opt-in peer benchmarks enabled privately." : "Peer benchmarks turned off.");
    } catch (err) {
      showToast(err.message || "Could not update benchmark setting", "error");
    } finally {
      setTogglingBench(false);
    }
  }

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
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-forest">
            <Sparkles className="h-3.5 w-3.5" />
            Shop Intelligence &amp; Forecasting Studio
          </div>
          <h1 className="mt-0.5 text-2xl font-extrabold tracking-tight text-ink">Business Analytics &amp; Forecasting</h1>
          <p className="text-sm text-stone-500">
            Test restock scenarios, forecast 14-day cash, predict product stockouts, score customer credit, and tune safety rules.
          </p>
        </div>
        <div className="inline-flex rounded-xl border border-stone-200 bg-white p-1 shadow-sm">
          {[7, 14, 30].map((d) => (
            <button
              key={d}
              type="button"
              onClick={() => setDays(d)}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                days === d ? "bg-forest text-white shadow-sm" : "text-stone-600 hover:text-ink"
              }`}
            >
              Last {d} Days
            </button>
          ))}
        </div>
      </div>

      {/* 1. INTERACTIVE WHAT-IF RESTOCK & 14-DAY CASH SIMULATOR */}
      {simForecast && (
        <div className="card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-forest" />
                <h2 className="text-base font-bold text-ink">14-Day Cash Forecast &amp; What-If Restock Simulator</h2>
              </div>
              <p className="mt-0.5 text-xs text-stone-500">{simForecast.model_note}</p>
            </div>
            <div className="flex items-center gap-2">
              {(simSpendKes > 0 || simCollectKes > 0) && (
                <button
                  type="button"
                  onClick={() => {
                    setSimSpendKes(0);
                    setSimCollectKes(0);
                    runSimulation(0, 0);
                  }}
                  className="inline-flex items-center gap-1 rounded-lg border border-stone-200 bg-paper px-2.5 py-1 text-xs font-semibold text-stone-600 hover:text-ink"
                >
                  <RefreshCw className="h-3 w-3" /> Reset Scenario
                </button>
              )}
              <span
                className={`rounded-full px-3 py-1 text-xs font-bold ${
                  simForecast.verdict === "safe"
                    ? "bg-emerald-50 text-emerald-800"
                    : simForecast.verdict === "caution"
                    ? "bg-amber-50 text-amber-900"
                    : "bg-red-50 text-red-800"
                }`}
              >
                {simulating
                  ? "Recalculating..."
                  : simForecast.verdict === "safe"
                  ? "Safe Trajectory"
                  : simForecast.verdict === "caution"
                  ? "Dips Into Safety Reserve"
                  : "Cash Crunch Risk"}
              </span>
            </div>
          </div>

          <div className="mt-5 grid gap-6 lg:grid-cols-12">
            {/* Sliders & Verdict */}
            <div className="space-y-4 rounded-2xl border border-stone-200/80 bg-paper p-4 lg:col-span-4">
              <div>
                <div className="flex items-center justify-between text-xs font-bold text-ink">
                  <span>Planned Stock Order Today</span>
                  <span className="tabular-nums text-forest">{formatMoney(simSpendKes * 100, curr)}</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={maxSpendSlider}
                  step={500}
                  value={simSpendKes}
                  onChange={(e) => {
                    const v = Number(e.target.value);
                    setSimSpendKes(v);
                    runSimulation(v, simCollectKes);
                  }}
                  className="range-slider mt-2 w-full"
                />
                <p className="mt-1 text-[11px] text-stone-500">
                  See how a stock purchase today impacts your next 14 days after upcoming supplier bills.
                </p>
              </div>

              <div className="border-t border-stone-200/80 pt-3">
                <div className="flex items-center justify-between text-xs font-bold text-ink">
                  <span>Customer Credit You Collect</span>
                  <span className="tabular-nums text-emerald-700">+{formatMoney(simCollectKes * 100, curr)}</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={maxCollectSlider}
                  step={250}
                  value={simCollectKes}
                  onChange={(e) => {
                    const v = Number(e.target.value);
                    setSimCollectKes(v);
                    runSimulation(simSpendKes, v);
                  }}
                  className="range-slider mt-2 w-full"
                />
                <p className="mt-1 text-[11px] text-stone-500">
                  Test collecting part of your open customer debt before placing a bigger order.
                </p>
              </div>

              <div
                className={`rounded-xl border p-3 text-xs leading-relaxed ${
                  simForecast.verdict === "safe"
                    ? "border-emerald-200 bg-emerald-50/70 text-emerald-950"
                    : simForecast.verdict === "caution"
                    ? "border-amber-200 bg-amber-50/80 text-amber-950"
                    : "border-red-200 bg-red-50/80 text-red-950"
                }`}
              >
                <div className="font-bold">Scenario Verdict</div>
                <p className="mt-1">{simForecast.headline}</p>
                <div className="mt-2 flex items-center justify-between border-t border-black/10 pt-2 text-[11px] font-semibold tabular-nums">
                  <span>Lowest Cash ({simForecast.lowest_cash_date}):</span>
                  <span>{formatMoney(simForecast.lowest_projected_cash_minor, curr)}</span>
                </div>
              </div>
            </div>

            {/* Interactive Forecast Trajectory Chart */}
            <div className="lg:col-span-8">
              <CashTrajectoryChart
                history={simForecast.history}
                forecast={simForecast.forecast}
                reserveFloorMinor={simForecast.reserve_floor_minor}
                currency={curr}
                height={275}
              />
            </div>
          </div>
        </div>
      )}

      {/* 2. SHOP HEALTH PILLARS + AUTOMATED ANOMALY MONITOR */}
      {health && (
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="card p-6 lg:col-span-7">
            <div className="flex flex-wrap items-center gap-4">
              <HealthScoreRing score={health.score} rating={health.rating} size={92} strokeWidth={8} />
              <div className="min-w-0 flex-1">
                <h2 className="text-base font-bold text-ink">Shop Financial Health Breakdown</h2>
                <p className="mt-0.5 text-xs text-stone-500">
                  Five transparent signals calculated live from your cash, profit margin, credit book, stock flow, and daily cash counts.
                </p>
              </div>
            </div>

            <div className="mt-5 space-y-3">
              {health.pillars.map((p) => (
                <div key={p.key}>
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold text-ink">{p.label}</span>
                    <span className="font-bold tabular-nums text-forest">
                      {p.score} / {p.max}
                    </span>
                  </div>
                  <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-stone-100">
                    <div
                      className="h-full rounded-full bg-forest transition-all duration-500"
                      style={{ width: `${p.pct}%` }}
                    />
                  </div>
                  <p className="mt-0.5 text-[11px] text-stone-500">{p.note}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="card p-6 lg:col-span-5">
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-forest" />
              <h2 className="text-base font-bold text-ink">Automated Anomaly &amp; Leak Watch</h2>
            </div>
            <p className="mt-1 text-xs text-stone-500">
              Compares daily expenses, sales swings, withdrawals, and cash variances against your shop&apos;s normal baseline.
            </p>
            <div className="mt-4 space-y-3">
              {anomalies.length === 0 ? (
                <div className="rounded-2xl border border-emerald-200/70 bg-emerald-50/60 p-4 text-xs text-emerald-950">
                  <div className="font-bold">All patterns within your normal range</div>
                  <p className="mt-1 text-emerald-900/80">
                    No unusual expense spikes, sharp sales drops, or cash variance drifts detected in the last 30 days.
                  </p>
                </div>
              ) : (
                anomalies.map((a) => (
                  <div
                    key={a.code}
                    className={`rounded-2xl border p-4 text-xs ${
                      a.severity === "alert"
                        ? "border-red-200 bg-red-50/75 text-red-950"
                        : a.severity === "watch"
                        ? "border-amber-200 bg-amber-50/75 text-amber-950"
                        : "border-emerald-200 bg-emerald-50/75 text-emerald-950"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold">{a.title}</span>
                      <span className="text-[10px] font-bold uppercase opacity-75">{a.date}</span>
                    </div>
                    <p className="mt-1 leading-relaxed opacity-90">{a.explanation}</p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}

      {/* 3. PRODUCT DEMAND VELOCITY, STOCKOUT COUNTDOWN & ABC PORTFOLIO MATRIX */}
      {prodIntel && (
        <div className="card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <Clock className="h-4 w-4 text-forest" />
                <h2 className="text-base font-bold text-ink">Product Velocity, Stockout Predictions &amp; ABC Portfolio</h2>
              </div>
              <p className="mt-0.5 text-xs text-stone-500">
                EWMA daily sales velocity predicts stockout dates, 14-day reorder quantities, and classifies items by profit &amp; speed.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {QUADRANT_FILTERS.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setQuadrantFilter(f.id)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                    quadrantFilter === f.id
                      ? "bg-forest text-white"
                      : "bg-paper text-stone-600 hover:bg-stone-200/70"
                  }`}
                >
                  {f.label}
                  {f.id !== "all" && (
                    <span className="ml-1 opacity-75">({prodIntel.quadrant_counts?.[f.id] || 0})</span>
                  )}
                </button>
              ))}
            </div>
          </div>

          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-stone-200 text-xs uppercase text-stone-500">
                <tr>
                  <th className="pb-2">Product</th>
                  <th className="pb-2">Category Role</th>
                  <th className="pb-2 text-right">On Hand</th>
                  <th className="pb-2 text-right">Pace / Day</th>
                  <th className="pb-2 text-right">Days Left</th>
                  <th className="pb-2 text-right">14d Reorder</th>
                  <th className="pb-2 text-right">Margin</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {filteredProducts.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="py-6 text-center text-xs text-stone-500">
                      No products in this classification yet.
                    </td>
                  </tr>
                ) : (
                  filteredProducts.slice(0, 12).map((item) => (
                    <tr key={item.product_id}>
                      <td className="py-2.5">
                        <div className="font-semibold text-ink">{item.name}</div>
                        <div className="text-[11px] text-stone-500">{item.advice}</div>
                      </td>
                      <td className="py-2.5">
                        <span
                          className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                            item.quadrant === "star"
                              ? "bg-emerald-100 text-emerald-800"
                              : item.quadrant === "steady_mover"
                              ? "bg-sky-100 text-sky-800"
                              : item.quadrant === "high_margin_niche"
                              ? "bg-indigo-100 text-indigo-800"
                              : "bg-amber-100 text-amber-900"
                          }`}
                        >
                          {item.quadrant_label}
                        </span>
                      </td>
                      <td className="py-2.5 text-right tabular-nums">
                        {item.quantity_on_hand} {item.unit}
                      </td>
                      <td className="py-2.5 text-right tabular-nums">{item.daily_velocity}</td>
                      <td className="py-2.5 text-right tabular-nums">
                        {item.predicted_days_until_stockout !== null ? (
                          <span
                            className={`font-bold ${
                              item.predicted_days_until_stockout <= 5 ? "text-red-700" : "text-ink"
                            }`}
                          >
                            ~{item.predicted_days_until_stockout}d
                          </span>
                        ) : (
                          <span className="text-stone-400">No sales</span>
                        )}
                      </td>
                      <td className="py-2.5 text-right tabular-nums">
                        {item.recommended_reorder_qty > 0 ? (
                          <div>
                            <div className="font-bold text-forest">
                              +{item.recommended_reorder_qty} {item.unit}
                            </div>
                            <div className="text-[10px] text-stone-500">
                              ~{formatMoney(item.estimated_reorder_cost_minor, curr)}
                            </div>
                          </div>
                        ) : (
                          <span className="text-stone-400">Covered</span>
                        )}
                      </td>
                      <td className="py-2.5 text-right text-xs font-bold tabular-nums text-forest">
                        {item.margin_pct}%
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 4. DAILY CASH FLOW BAR CHART (Preserved) */}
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
              <CartesianGrid strokeDasharray="3 3" stroke="#E8ECEA" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#57534E" }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fontSize: 11, fill: "#57534E" }} axisLine={false} tickLine={false} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Bar dataKey="Money In" fill="#114B3A" radius={[6, 6, 0, 0]} />
              <Bar dataKey="Money Spent" fill="#64748B" radius={[6, 6, 0, 0]} />
              <Bar dataKey="Personal Withdrawals" fill="#D97706" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* 5. PRODUCT MARGINS + CUSTOMER CREDIT RELIABILITY SCORES & AGING */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div className="card p-6 lg:col-span-6">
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

        <div className="card p-6 lg:col-span-6">
          <div className="flex items-center gap-2">
            <Users className="h-4 w-4 text-forest" />
            <h2 className="text-base font-bold text-ink">Customer Credit Reliability &amp; Aging</h2>
          </div>
          <p className="mt-0.5 text-xs text-stone-500">{credit?.policy_note}</p>
          <div className="mt-4 h-44 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={agingData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E8ECEA" vertical={false} />
                <XAxis dataKey="bucket" tick={{ fontSize: 10, fill: "#57534E" }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 10, fill: "#57534E" }} axisLine={false} tickLine={false} />
                <Tooltip />
                <Bar dataKey="amount" name={`Owed (${curr})`} fill="#B91C1C" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="mt-4 space-y-2">
            {customerScores.slice(0, 4).map((c) => (
              <div key={c.customer_id} className="flex items-center justify-between gap-2 rounded-xl bg-paper px-3 py-2.5 text-xs">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="truncate font-bold text-ink">{c.customer_name}</span>
                    <span className="text-[11px] font-semibold text-stone-500 tabular-nums">
                      {formatMoney(c.outstanding_minor, curr)}
                    </span>
                  </div>
                  <div className="mt-0.5 truncate text-[11px] text-stone-500">{c.summary}</div>
                </div>
                <span
                  className={`shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-bold tabular-nums ${
                    c.tier === "reliable"
                      ? "bg-emerald-100 text-emerald-800"
                      : c.tier === "watch"
                      ? "bg-amber-100 text-amber-900"
                      : "bg-red-100 text-red-800"
                  }`}
                >
                  Score {c.score}
                </span>
              </div>
            ))}
            {customerScores.length === 0 && credit?.debtors?.slice(0, 3).map((d) => (
              <div key={d.customer_id} className="flex items-center justify-between rounded-xl bg-paper px-3 py-2 text-xs">
                <div>
                  <div className="font-bold text-ink">{d.customer_name}</div>
                  <div className="text-stone-500">{d.explanation}</div>
                </div>
                <StatusBadge status={d.collection_priority} />
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* 5B. FORECAST ACCURACY BACK-TEST & OPT-IN ANONYMOUS PEER BENCHMARKS */}
      <div className="grid gap-5 lg:grid-cols-2">
        {/* Forecast Back-Test Honesty Proof */}
        <div className="card p-6 space-y-4">
          <div className="flex items-start justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-forest" />
                <h2 className="text-base font-extrabold text-ink">Forecast Accuracy Back-Test</h2>
              </div>
              <p className="mt-0.5 text-xs text-stone-500">
                Walk-forward replay checking how close past next-day predictions were to your real closing cash (zero look-ahead).
              </p>
            </div>
            {backtest?.quality && (
              <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-bold capitalize text-emerald-800">
                {backtest.quality}
              </span>
            )}
          </div>

          {!backtest ? (
            <p className="text-xs text-stone-500">Loading historical back-test...</p>
          ) : backtest.status !== "ok" ? (
            <div className="rounded-xl bg-stone-50 p-4 text-xs text-stone-600">{backtest.message}</div>
          ) : (
            <>
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                <div className="rounded-xl bg-paper p-3">
                  <div className="text-[10px] font-bold uppercase text-stone-400">Avg Error (MAE)</div>
                  <div className="mt-1 tabular-nums text-sm font-extrabold text-ink">
                    {formatMoney(backtest.mae_minor, curr)}
                  </div>
                </div>
                <div className="rounded-xl bg-paper p-3">
                  <div className="text-[10px] font-bold uppercase text-stone-400">Error Rate (MAPE)</div>
                  <div className="mt-1 tabular-nums text-sm font-extrabold text-forest">{backtest.mape_pct}%</div>
                </div>
                <div className="rounded-xl bg-paper p-3">
                  <div className="text-[10px] font-bold uppercase text-stone-400">Direction Hit</div>
                  <div className="mt-1 tabular-nums text-sm font-extrabold text-ink">
                    {backtest.direction_accuracy_pct}%
                  </div>
                </div>
                <div className="rounded-xl bg-paper p-3">
                  <div className="text-[10px] font-bold uppercase text-stone-400">Inside 80% Band</div>
                  <div className="mt-1 tabular-nums text-sm font-extrabold text-forest">
                    {backtest.within_confidence_band_pct}%
                  </div>
                </div>
              </div>
              <p className="text-xs text-stone-600">{backtest.message}</p>
              {backtest.points?.length > 0 && (
                <div className="h-44 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={backtest.points.slice(-10).map((p) => ({
                        label: p.label,
                        Actual: Math.round(p.actual_cash_minor / 100),
                        Predicted: Math.round(p.predicted_cash_minor / 100),
                      }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E7E5E4" />
                      <XAxis dataKey="label" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 10 }} width={56} />
                      <Tooltip />
                      <Legend wrapperStyle={{ fontSize: "11px" }} />
                      <Bar dataKey="Actual" fill="#114B3A" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="Predicted" fill="#94A3B8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </>
          )}
        </div>

        {/* Opt-In Anonymous Peer Benchmarks */}
        <div className="card p-6 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <BarChart2 className="h-4 w-4 text-forest" />
                <h2 className="text-base font-extrabold text-ink">Anonymous Peer Benchmarks (Opt-In)</h2>
              </div>
              <p className="mt-0.5 text-xs text-stone-500">
                Compare margins &amp; credit health privately against Kenyan retail reference medians. Your data is never shared.
              </p>
            </div>
            {["owner", "manager"].includes(activeBusiness?.role) && (
              <button
                type="button"
                disabled={togglingBench}
                onClick={() => handleToggleBenchmarkOptIn(!benchmarks?.opted_in)}
                className={`rounded-xl px-3 py-1.5 text-xs font-bold transition ${
                  benchmarks?.opted_in
                    ? "border border-stone-200 bg-stone-100 text-stone-700 hover:bg-stone-200"
                    : "bg-forest text-white hover:bg-forest-dark"
                }`}
              >
                {togglingBench ? "Updating..." : benchmarks?.opted_in ? "Opt Out" : "Enable Privately"}
              </button>
            )}
          </div>

          {!benchmarks ? (
            <p className="text-xs text-stone-500">Loading benchmark settings...</p>
          ) : !benchmarks.opted_in ? (
            <div className="rounded-xl border border-stone-200 bg-paper p-5 text-xs leading-relaxed text-stone-600">
              {benchmarks.message}
            </div>
          ) : (
            <div className="space-y-3">
              <div className="text-[11px] font-bold text-forest">{benchmarks.cohort_label}</div>
              {benchmarks.metrics.map((m) => (
                <div key={m.key} className="rounded-xl border border-stone-200 bg-paper p-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-ink">{m.label}</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        m.status === "above" ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {m.status === "above" ? "Ahead of Median" : "Room to Improve"}
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-center justify-between tabular-nums">
                    <span className="font-extrabold text-forest">
                      Your Shop: {m.your_value}
                      {m.unit}
                    </span>
                    <span className="text-stone-500">
                      Peer Median: {m.peer_median}
                      {m.unit}
                    </span>
                  </div>
                </div>
              ))}
              <p className="text-[11px] text-stone-400">{benchmarks.methodology_note}</p>
            </div>
          )}
        </div>
      </div>

      {/* 6. WORKING CAPITAL POLICY CONTROLS (Preserved) */}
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
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-stone-200 pt-4 sm:col-span-2 lg:col-span-4">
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
