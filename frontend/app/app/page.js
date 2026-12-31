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
