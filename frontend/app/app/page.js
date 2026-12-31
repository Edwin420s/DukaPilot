"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowRight,
  ArrowUpRight,
  Banknote,
  CheckCircle2,
  HandCoins,
  Lightbulb,
  Package,
  Receipt,
  RefreshCw,
  ShoppingBag,
  Split,
  Truck,
  Wallet,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney } from "@/lib/money";
import MetricCard from "@/components/ui/MetricCard";
import StatusBadge from "@/components/ui/StatusBadge";

const PERIOD_OPTIONS = [
  { id: "7", label: "Last 7 Days", days: 7 },
  { id: "30", label: "Last 30 Days", days: 30 },
  { id: "90", label: "Last 90 Days", days: 90 },
];

export default function DashboardPage() {
  const { activeBusiness, activeBusinessId, openQuickRecord, refreshTick, t, lang } = useApp();
  const [periodDays, setPeriodDays] = useState("30");
  const [overview, setOverview] = useState(null);
  const [recs, setRecs] = useState([]);
  const [recentTxs, setRecentTxs] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!activeBusinessId) return;
    let alive = true;

    async function load() {
      setLoading(true);
      try {
        const end = new Date();
        const start = new Date(Date.now() - (parseInt(periodDays, 10) - 1) * 86400000);
        const qs = `?period_start=${start.toISOString().slice(0, 10)}&period_end=${end.toISOString().slice(0, 10)}`;
        const [ov, insights, txResp] = await Promise.all([
          apiRequest(`/businesses/${activeBusinessId}/overview${qs}`),
          apiRequest(`/businesses/${activeBusinessId}/insights`),
          apiRequest(`/businesses/${activeBusinessId}/transactions?limit=8`),
        ]);
        if (!alive) return;
        setOverview(ov);
        setRecs(insights || []);
        setRecentTxs(txResp?.items || []);
      } catch {
        // gracefully keep previous state if offline
      } finally {
        if (alive) setLoading(false);
      }
    }
    load();
    return () => { alive = false; };
  }, [activeBusinessId, periodDays, refreshTick]);

  if (!activeBusiness) {
    return (
      <div className="card p-8 text-center">
        <h2 className="text-lg font-bold text-ink">No active shop selected</h2>
        <p className="mt-1 text-sm text-stone-600">Set up your shop to see your live financial overview.</p>
        <Link href="/onboarding" className="btn-primary mt-4">Set Up My Shop</Link>
      </div>
    );
  }

  const curr = activeBusiness.currency || "KES";
  const fin = overview?.financial_overview;
  const perf = overview?.performance_overview;
  const op = overview?.operational_overview;
  const wc = overview?.working_capital;
  const comp = overview?.data_completeness;
  const todayStats = overview?.today;

  return (
    <div className="space-y-6">
      {/* Header + Period Selector */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-ink">{t("dashboard.greeting")}</h1>
          <p className="mt-0.5 text-xs text-stone-500">
            {overview
              ? `Period: ${overview.period.start} to ${overview.period.end} · Synced ${overview.last_synced_at.slice(11, 16)} UTC`
              : "Loading live numbers from your ledger..."}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-xl border border-stone-200 bg-white p-1">
            {PERIOD_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setPeriodDays(opt.id)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  periodDays === opt.id ? "bg-forest text-white" : "text-stone-600 hover:text-ink"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Data Completeness Banner (honest transparency — never implies unreconciled data is complete) */}
      {comp && comp.warnings?.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-xs text-amber-950">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
            <div>
              <span className="font-bold">Cash Check Reminder: </span>
              {comp.warnings.join(" ")}
            </div>
          </div>
          <Link href="/app/money" className="font-bold text-amber-900 underline underline-offset-2">
            Count Cash Now &rarr;
          </Link>
        </div>
      )}

      {/* Quick Everyday Shopkeeper Actions */}
      {activeBusiness.role !== "viewer" && (
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
          <button
            type="button"
            onClick={() => openQuickRecord("cash_sale")}
            className="card flex items-center gap-3 p-3.5 text-left transition hover:border-forest"
          >
            <span className="rounded-xl bg-forest-soft p-2.5 text-forest">
              <ShoppingBag className="h-4 w-4" />
            </span>
            <div>
              <div className="text-sm font-bold text-ink">{t("actions.recordSale")}</div>
              <div className="text-[11px] text-stone-500">Cash or M-Pesa</div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => openQuickRecord("expense")}
            className="card flex items-center gap-3 p-3.5 text-left transition hover:border-forest"
          >
            <span className="rounded-xl bg-amber-50 p-2.5 text-amber-800">
              <Receipt className="h-4 w-4" />
            </span>
            <div>
              <div className="text-sm font-bold text-ink">{t("actions.recordExpense")}</div>
              <div className="text-[11px] text-stone-500">Rent, power, wages</div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => openQuickRecord("customer_payment")}
            className="card flex items-center gap-3 p-3.5 text-left transition hover:border-forest"
          >
            <span className="rounded-xl bg-sky-50 p-2.5 text-sky-700">
              <HandCoins className="h-4 w-4" />
            </span>
            <div>
              <div className="text-sm font-bold text-ink">{t("actions.recordRepayment")}</div>
              <div className="text-[11px] text-stone-500">Collect customer credit</div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => openQuickRecord("owner_withdrawal")}
            className="card flex items-center gap-3 p-3.5 text-left transition hover:border-forest"
          >
            <span className="rounded-xl bg-stone-100 p-2.5 text-stone-700">
              <Split className="h-4 w-4" />
            </span>
            <div>
              <div className="text-sm font-bold text-ink">{t("actions.recordWithdrawal")}</div>
              <div className="text-[11px] text-stone-500">Separate home spending</div>
            </div>
          </button>
        </div>
      )}

      {loading && !overview ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="card h-32 animate-pulse bg-white/70" />
          ))}
        </div>
      ) : overview && (
        <>
          {/* HERO: Safe to Spend on New Stock + Transparent Working Capital Breakdown */}
          <div className="grid gap-5 lg:grid-cols-12">
            <div className="rounded-3xl bg-forest p-6 text-white shadow-soft lg:col-span-7">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-bold uppercase tracking-wider text-emerald-200">
                  {t("dashboard.safeToSpend")}
                </span>
                <Link
                  href="/app/analytics"
                  className="rounded-full bg-white/15 px-3 py-1 text-[11px] font-semibold text-white hover:bg-white/25"
                >
                  Adjust Reserve Rules &rarr;
                </Link>
              </div>
              <div className="mt-2 text-4xl font-extrabold tracking-tight tabular-nums">
                {formatMoney(wc.safe_to_spend_on_stock_minor, curr)}
              </div>
              <p className="mt-1.5 text-xs text-emerald-100/90">{t("dashboard.safeToSpendSub")}</p>

              {/* Plain-language Working Capital Formula Breakdown */}
              <div className="mt-5 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                <div className="rounded-2xl bg-white/10 p-3">
                  <div className="text-[11px] text-emerald-100">Cash &amp; M-Pesa</div>
                  <div className="mt-1 text-sm font-bold tabular-nums">{formatMoney(wc.available_cash_minor, curr)}</div>
                </div>
                <div className="rounded-2xl bg-white/10 p-3">
                  <div className="text-[11px] text-emerald-100">+ Eligible Credit ({wc.policy.receivable_eligibility_pct}%)</div>
                  <div className="mt-1 text-sm font-bold tabular-nums">{formatMoney(wc.eligible_receivables_minor, curr)}</div>
                </div>
                <div className="rounded-2xl bg-white/10 p-3">
                  <div className="text-[11px] text-emerald-100">&minus; Bills Due ({wc.policy.payable_window_days}d)</div>
                  <div className="mt-1 text-sm font-bold tabular-nums text-amber-200">
                    {formatMoney(wc.immediate_obligations_minor, curr)}
                  </div>
                </div>
                <div className="rounded-2xl bg-white/10 p-3">
                  <div className="text-[11px] text-emerald-100">&minus; Safety Reserve</div>
                  <div className="mt-1 text-sm font-bold tabular-nums text-amber-200">
                    {formatMoney(wc.protected_reserves_minor, curr)}
                  </div>
                </div>
              </div>
            </div>

            {/* Today's Cash Movement Snapshot */}
            <div className="card flex flex-col justify-between p-6 lg:col-span-5">
              <div>
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-stone-500">
                    Today&apos;s Pulse ({todayStats.date})
                  </span>
                  <span className="text-xs font-semibold text-stone-500">
                    {todayStats.transactions_count} recorded
                  </span>
                </div>
                <div className="mt-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 text-sm text-stone-600">
                      <ArrowDownLeft className="h-4 w-4 text-emerald-600" />
                      {t("dashboard.todayReceived")}
                    </span>
                    <span className="text-base font-bold text-emerald-700 tabular-nums">
                      {formatMoney(todayStats.money_received_minor, curr)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 text-sm text-stone-600">
                      <ArrowUpRight className="h-4 w-4 text-stone-500" />
                      {t("dashboard.todaySpent")}
                    </span>
                    <span className="text-base font-bold text-ink tabular-nums">
                      {formatMoney(todayStats.money_spent_minor, curr)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 text-sm text-stone-600">
                      <Split className="h-4 w-4 text-amber-700" />
                      {t("dashboard.personalWithdrawals")}
                    </span>
                    <span className="text-base font-bold text-amber-800 tabular-nums">
                      {formatMoney(todayStats.personal_withdrawals_minor, curr)}
                    </span>
                  </div>
                </div>
              </div>

              <div className="mt-5 flex items-center justify-between border-t border-stone-200 pt-3.5">
                <span className="text-xs font-semibold text-stone-500">Today&apos;s Net Cash Change</span>
                <span className="text-lg font-extrabold text-ink tabular-nums">
                  {formatMoney(todayStats.net_cash_movement_minor, curr, { showPlus: true })}
                </span>
              </div>
            </div>
          </div>

          {/* 4 Key Financial Cards */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              title={t("dashboard.cashAvailable")}
              value={formatMoney(fin.closing_cash_minor, curr)}
              subtitle={`Opened period at ${formatMoney(fin.opening_cash_minor, curr)}`}
              icon={Wallet}
            />
            <MetricCard
              title={t("dashboard.netProfit")}
              value={formatMoney(perf.net_operating_result_minor, curr)}
              subtitle={`Sales ${formatMoney(perf.total_revenue_minor, curr)} · Margin ${perf.net_margin_pct}%`}
              icon={Banknote}
              tone={perf.net_operating_result_minor >= 0 ? "sage" : "danger"}
            />
            <MetricCard
              title={t("dashboard.customerCredit")}
              value={formatMoney(fin.outstanding_receivables_minor, curr)}
              subtitle={
                fin.overdue_receivables_minor > 0
                  ? `${formatMoney(fin.overdue_receivables_minor, curr)} overdue — not yet cash`
                  : "All customer balances within due dates"
              }
              icon={HandCoins}
              tone={fin.overdue_receivables_minor > 0 ? "danger" : "default"}
            />
            <MetricCard
              title={t("dashboard.supplierBills")}
              value={formatMoney(fin.outstanding_payables_minor, curr)}
              subtitle={`${formatMoney(fin.immediate_obligations_minor, curr)} due within ${wc.policy.payable_window_days} days`}
              icon={Truck}
              tone={fin.immediate_obligations_minor > 0 ? "warm" : "default"}
            />
          </div>

          {/* Payment Accounts + Profit vs Personal Separation */}
          <div className="grid gap-5 lg:grid-cols-12">
            <div className="card p-5 lg:col-span-6">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-ink">Where Your Money Sits Right Now</h2>
                <Link href="/app/money" className="text-xs font-bold text-forest hover:underline">
                  Count &amp; Reconcile &rarr;
                </Link>
              </div>
              <div className="mt-4 space-y-2.5">
                {fin.payment_accounts.map((acc) => (
                  <div
                    key={acc.account_id}
                    className="flex items-center justify-between rounded-xl border border-stone-200/80 bg-paper px-4 py-3"
                  >
                    <div>
                      <div className="text-sm font-bold text-ink">{acc.name}</div>
                      <div className="text-[11px] text-stone-500">
                        {acc.account_ref || acc.provider_name || acc.account_type.replace("_", " ")}
                        {acc.last_reconciled_date
                          ? ` · Checked ${acc.last_reconciled_date}`
                          : " · Not checked recently"}
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="text-base font-extrabold text-ink tabular-nums">
                        {formatMoney(acc.balance_minor, curr)}
                      </div>
                      {acc.is_reconciled_recently ? (
                        <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700">
                          <CheckCircle2 className="h-3 w-3" /> Checked
                        </span>
                      ) : (
                        <span className="text-[11px] font-medium text-amber-700">Check due</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="card p-5 lg:col-span-6">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-ink">Shop Performance vs. Personal Drawings</h2>
                <Link href="/app/expenses" className="text-xs font-bold text-forest hover:underline">
                  View Breakdown &rarr;
                </Link>
              </div>
              <div className="mt-4 space-y-2.5 text-sm">
                <div className="flex justify-between py-1">
                  <span className="text-stone-600">Total Sales &amp; Income</span>
                  <span className="font-bold text-ink tabular-nums">{formatMoney(perf.total_revenue_minor, curr)}</span>
                </div>
                <div className="flex justify-between py-1">
                  <span className="text-stone-600">Cost of Stock Sold (COGS)</span>
                  <span className="font-semibold text-stone-700 tabular-nums">&minus; {formatMoney(perf.cogs_minor, curr)}</span>
                </div>
                <div className="flex justify-between border-t border-stone-100 py-1.5">
                  <span className="font-semibold text-ink">Gross Profit ({perf.gross_margin_pct}%)</span>
                  <span className="font-bold text-ink tabular-nums">{formatMoney(perf.gross_profit_minor, curr)}</span>
                </div>
                <div className="flex justify-between py-1">
                  <span className="text-stone-600">Shop Operating Expenses</span>
                  <span className="font-semibold text-stone-700 tabular-nums">&minus; {formatMoney(perf.operating_expenses_minor, curr)}</span>
                </div>
                <div className="flex justify-between rounded-xl bg-forest-soft px-3.5 py-2.5">
                  <span className="font-bold text-forest">Net Shop Operating Profit</span>
                  <span className="text-base font-extrabold text-forest tabular-nums">
                    {formatMoney(perf.net_operating_result_minor, curr)}
                  </span>
                </div>
                <div className="flex justify-between rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2.5">
                  <div>
                    <div className="font-bold text-amber-950">Personal Withdrawals (Separate)</div>
                    <div className="text-[11px] text-amber-800">Not deducted from shop operating profit</div>
                  </div>
                  <span className="text-base font-extrabold text-amber-900 tabular-nums">
                    {formatMoney(perf.personal_withdrawals_minor, curr)}
                  </span>
                </div>
              </div>
            </div>
          </div>

          {/* Prioritized Next Actions + Recent Activity */}
          <div className="grid gap-5 lg:grid-cols-12">
            <div className="card p-5 lg:col-span-6">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Lightbulb className="h-4 w-4 text-forest" />
                  <h2 className="text-base font-bold text-ink">{t("dashboard.priorityActions")}</h2>
                </div>
                <Link href="/app/assistant" className="text-xs font-bold text-forest hover:underline">
                  Ask Advisor &rarr;
                </Link>
              </div>
              <div className="mt-4 space-y-3">
                {recs.length === 0 ? (
                  <p className="rounded-xl bg-paper p-4 text-sm text-stone-600">
                    Everything looks healthy! No urgent cash, stock, or credit warnings right now.
                  </p>
                ) : (
                  recs.slice(0, 4).map((r) => (
                    <div key={r.id} className="rounded-xl border border-stone-200 bg-paper p-4">
                      <div className="flex items-start justify-between gap-2">
                        <div className="text-sm font-bold text-ink">{r.title}</div>
                        <StatusBadge status={r.priority} />
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-stone-600">{r.explanation}</p>
                      <div className="mt-2 text-xs font-semibold text-forest">
                        Next step: {r.required_user_action}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="card p-5 lg:col-span-6">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-ink">{t("dashboard.recentActivity")}</h2>
                <Link href="/app/transactions" className="text-xs font-bold text-forest hover:underline">
                  View All &rarr;
                </Link>
              </div>
              <div className="mt-4 divide-y divide-stone-100">
                {recentTxs.length === 0 ? (
                  <p className="py-8 text-center text-sm text-stone-500">
                    No activity recorded yet. Tap &ldquo;+ Record&rdquo; above to log your first sale or expense.
                  </p>
                ) : (
                  recentTxs.map((tx) => {
                    const isInflow = ["cash_sale", "customer_payment", "other_income", "owner_contribution"].includes(tx.tx_type);
                    return (
                      <div key={tx.id} className="flex items-center justify-between gap-3 py-3">
                        <div className="min-w-0">
                          <div className="truncate text-sm font-semibold text-ink">{tx.description}</div>
                          <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-stone-500">
                            <span>{tx.tx_date}</span>
                            <span>·</span>
                            <span className="capitalize">{t(`txTypes.${tx.tx_type}`)}</span>
                            {tx.mpesa_reference && <StatusBadge status={tx.verification_status} />}
                          </div>
                        </div>
                        <div className="text-right shrink-0">
                          <div
                            className={`text-sm font-bold tabular-nums ${
                              tx.status === "reversed"
                                ? "text-stone-400 line-through"
                                : isInflow
                                ? "text-emerald-700"
                                : "text-ink"
                            }`}
                          >
                            {isInflow ? "+" : "-"} {formatMoney(tx.amount_minor, curr)}
                          </div>
                          <div className="text-[11px] uppercase text-stone-400">{tx.payment_method}</div>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          </div>

          {/* Stock Health Strip */}
          <div className="card flex flex-wrap items-center justify-between gap-4 p-5">
            <div className="flex items-center gap-3">
              <div className="rounded-2xl bg-forest-soft p-3 text-forest">
                <Package className="h-5 w-5" />
              </div>
              <div>
                <div className="text-sm font-bold text-ink">
                  Shop Stock Value: {formatMoney(op.inventory_value_minor, curr)} ({op.product_count} products)
                </div>
                <p className="text-xs text-stone-500">
                  {op.low_stock_count} low-stock item(s) · {op.slow_moving_count} slow-moving item(s) holding{" "}
                  {formatMoney(op.slow_moving_capital_minor, curr)}
                </p>
              </div>
            </div>
            <Link href="/app/inventory" className="btn-secondary">
              Inspect Stock <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </>
      )}
    </div>
  );
}
