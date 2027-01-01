"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDownLeft,
  ArrowRight,
  ArrowUpRight,
  Banknote,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Flame,
  HandCoins,
  Info,
  Lightbulb,
  MoonStar,
  Package,
  Receipt,
  ShieldAlert,
  ShoppingBag,
  Sparkles,
  Split,
  Target,
  TrendingUp,
  Truck,
  Wallet,
  X,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney } from "@/lib/money";
import MetricCard from "@/components/ui/MetricCard";
import StatusBadge from "@/components/ui/StatusBadge";
import HealthScoreRing from "@/components/ui/HealthScoreRing";
import CashTrajectoryChart from "@/components/ui/CashTrajectoryChart";
import MoneyCompositionBar from "@/components/ui/MoneyCompositionBar";

const PERIOD_OPTIONS = [
  { id: "7", label: "Last 7 Days", days: 7 },
  { id: "30", label: "Last 30 Days", days: 30 },
  { id: "90", label: "Last 90 Days", days: 90 },
];

export default function DashboardPage() {
  const { activeBusiness, activeBusinessId, openQuickRecord, refreshTick, t, lang } = useApp();
  const [periodDays, setPeriodDays] = useState("30");
  const [overview, setOverview] = useState(null);
  const [story, setStory] = useState(null);
  const [goals, setGoals] = useState(null);
  const [recs, setRecs] = useState([]);
  const [recentTxs, setRecentTxs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showAwcDetails, setShowAwcDetails] = useState(false);
  const [showHealthPillars, setShowHealthPillars] = useState(false);
  const [simSpendKes, setSimSpendKes] = useState(0);
  const [tourOpen, setTourOpen] = useState(false);

  useEffect(() => {
    if (typeof window !== "undefined") {
      setTourOpen(window.localStorage.getItem("dukapilot_tour_dismissed") !== "1");
    }
  }, []);

  function dismissTour() {
    setTourOpen(false);
    if (typeof window !== "undefined") {
      window.localStorage.setItem("dukapilot_tour_dismissed", "1");
    }
  }

  useEffect(() => {
    if (!activeBusinessId) return;
    let alive = true;

    async function load() {
      setLoading(true);
      try {
        const end = new Date();
        const start = new Date(Date.now() - (parseInt(periodDays, 10) - 1) * 86400000);
        const qs = `?period_start=${start.toISOString().slice(0, 10)}&period_end=${end.toISOString().slice(0, 10)}`;
        const [ov, st, gl, insights, txResp] = await Promise.all([
          apiRequest(`/businesses/${activeBusinessId}/overview${qs}`),
          apiRequest(`/businesses/${activeBusinessId}/intelligence/story?language=${lang}&horizon_days=14`).catch(() => null),
          apiRequest(`/businesses/${activeBusinessId}/goals`).catch(() => null),
          apiRequest(`/businesses/${activeBusinessId}/insights`),
          apiRequest(`/businesses/${activeBusinessId}/transactions?limit=8`),
        ]);
        if (!alive) return;
        setOverview(ov);
        setStory(st);
        setGoals(gl);
        setRecs(insights || []);
        setRecentTxs(txResp?.items || []);
        setSimSpendKes(0);
      } catch {
        // gracefully keep previous state if offline
      } finally {
        if (alive) setLoading(false);
      }
    }
    load();
    return () => { alive = false; };
  }, [activeBusinessId, periodDays, refreshTick, lang]);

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

  const health = story?.health;
  const narrative = story?.story;
  const forecast = story?.cash_forecast;
  const moneyComp = story?.money_composition;
  const urgentStockouts = story?.product_intelligence?.urgent_stockouts || [];
  const anomalies = story?.anomalies || [];
  const customerScores = story?.customer_scores || [];

  // Instant inline restock check math derived directly from real AWC & cash
  const maxSimKes = wc ? Math.max(5000, Math.round(Math.max(wc.available_cash_minor, wc.safe_to_spend_on_stock_minor, 500000) / 100)) : 50000;
  const simSpendMinor = simSpendKes * 100;
  const remainingSafeAfterOrder = wc ? wc.safe_to_spend_on_stock_minor - simSpendMinor : 0;
  const remainingCashAfterOrder = wc ? wc.available_cash_minor - simSpendMinor : 0;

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
        <div className="flex flex-wrap items-center gap-2">
          <Link href="/app/sell" className="btn-primary py-2 text-xs">
            <ShoppingBag className="h-3.5 w-3.5" />
            {lang === "sw" ? "Uza Haraka" : "Quick Sell"}
          </Link>
          <Link href="/app/close-day" className="btn-secondary py-2 text-xs">
            <MoonStar className="h-3.5 w-3.5 text-forest" />
            {lang === "sw" ? "Funga Duka" : "Close Day"}
          </Link>
          <div className="inline-flex rounded-xl border border-stone-200/80 bg-white p-1 shadow-sm">
            {PERIOD_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setPeriodDays(opt.id)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  periodDays === opt.id ? "bg-forest text-white shadow-sm" : "text-stone-600 hover:text-ink"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Dismissible First-Time Guided Tour */}
      {tourOpen && (
        <div className="rounded-2xl border border-forest/20 bg-white p-4 shadow-sm">
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="text-xs font-bold uppercase tracking-wider text-forest">
                {lang === "sw" ? "Mwongozo wa Dakika 1" : "Quick Start · 3 Daily Habits"}
              </div>
              <p className="mt-0.5 text-xs text-stone-600">
                Follow these three 1-minute habits every day so your Safe-to-Spend number stays sharp and trustworthy:
              </p>
            </div>
            <button
              type="button"
              onClick={dismissTour}
              className="rounded-lg p-1 text-stone-400 hover:bg-stone-100 hover:text-ink"
              aria-label="Dismiss quick start tour"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="mt-3 grid gap-2.5 sm:grid-cols-3">
            <Link href="/app/sell" className="rounded-xl border border-stone-200/80 bg-paper p-3 hover:border-forest/40 transition">
              <div className="text-xs font-bold text-ink">1. Sell at the Counter →</div>
              <div className="mt-0.5 text-[11px] text-stone-500">Tap tiles, scan barcodes, or paste M-Pesa SMS.</div>
            </Link>
            <Link href="/app/customers" className="rounded-xl border border-stone-200/80 bg-paper p-3 hover:border-forest/40 transition">
              <div className="text-xs font-bold text-ink">2. Collect Overdue Credit →</div>
              <div className="mt-0.5 text-[11px] text-stone-500">Send polite 1-tap WhatsApp reminders with your Till.</div>
            </Link>
            <Link href="/app/close-day" className="rounded-xl border border-stone-200/80 bg-paper p-3 hover:border-forest/40 transition">
              <div className="text-xs font-bold text-ink">3. Close the Day in 2 Min →</div>
              <div className="mt-0.5 text-[11px] text-stone-500">Count your cash box &amp; get tomorrow&apos;s plan on WhatsApp.</div>
            </Link>
          </div>
        </div>
      )}

      {/* Compact Weekly Goal & Streak Progress Strip */}
      {goals && (
        <div className="card flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-amber-50 text-amber-600">
              <Flame className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-extrabold text-ink">
                  {goals.current_streak_days > 0
                    ? `${goals.current_streak_days}-Day Bookkeeping Streak`
                    : "Start Today's Streak"}
                </span>
                {goals.longest_streak_days > 1 && (
                  <span className="rounded-full bg-stone-100 px-2 py-0.5 text-[10px] font-bold text-stone-600">
                    Best: {goals.longest_streak_days}d
                  </span>
                )}
              </div>
              <p className="mt-0.5 text-xs text-stone-500">{goals.nudge}</p>
            </div>
          </div>

          {goals.weekly_sales_goal_minor > 0 ? (
            <div className="w-full sm:w-64">
              <div className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-1 font-semibold text-stone-600">
                  <Target className="h-3.5 w-3.5 text-forest" /> Weekly Sales Goal
                </span>
                <span className="tabular-nums font-extrabold text-forest">{goals.sales_goal_pct}%</span>
              </div>
              <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-stone-100">
                <div
                  className="h-full rounded-full bg-forest transition-all"
                  style={{ width: `${Math.min(100, goals.sales_goal_pct || 0)}%` }}
                />
              </div>
              <div className="mt-1 flex justify-between text-[11px] text-stone-500 tabular-nums">
                <span>{formatMoney(goals.week_sales_minor, curr)} this week</span>
                <span>Target: {formatMoney(goals.weekly_sales_goal_minor, curr)}</span>
              </div>
            </div>
          ) : (
            <Link href="/app/settings" className="btn-secondary shrink-0 py-1.5 text-xs">
              <Target className="h-3.5 w-3.5 text-forest" /> Set Weekly Target
            </Link>
          )}
        </div>
      )}

      {/* Data Completeness Banner */}
      {comp && comp.warnings?.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200/90 bg-amber-50/80 px-4 py-3 text-xs text-amber-950">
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
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <button
            type="button"
            onClick={() => openQuickRecord("cash_sale")}
            className="card-interactive flex items-center gap-3 p-3.5 text-left"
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
            className="card-interactive flex items-center gap-3 p-3.5 text-left"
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
            className="card-interactive flex items-center gap-3 p-3.5 text-left"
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
            className="card-interactive flex items-center gap-3 p-3.5 text-left"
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
          {/* SECTION 1: TODAY'S SHOP STORY + FINANCIAL HEALTH RING */}
          {health && narrative && (
            <div className="card overflow-hidden p-5 sm:p-6">
              <div className="flex flex-col gap-5 lg:flex-row lg:items-center">
                <div className="flex items-center gap-4">
                  <HealthScoreRing score={health.score} rating={health.rating} size={96} strokeWidth={8} />
                  <div className="lg:hidden">
                    <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-forest">
                      <Sparkles className="h-3.5 w-3.5" />
                      {lang === "sw" ? "Hadithi ya Duka Leo" : "Your Shop's Story Today"}
                    </div>
                    <p className="mt-1 text-sm font-bold leading-snug text-ink">{narrative.headline}</p>
                  </div>
                </div>

                <div className="min-w-0 flex-1">
                  <div className="hidden items-center justify-between gap-2 lg:flex">
                    <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-forest">
                      <Sparkles className="h-3.5 w-3.5" />
                      {lang === "sw" ? "Hadithi ya Duka Leo" : "Your Shop's Story Today"}
                    </div>
                    <div className="flex items-center gap-3">
                      <button
                        type="button"
                        onClick={() => setShowHealthPillars((v) => !v)}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-stone-500 hover:text-ink"
                      >
                        {showHealthPillars ? "Hide score details" : "Why this score?"}
                        {showHealthPillars ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                      </button>
                      <Link href="/app/analytics" className="text-xs font-bold text-forest hover:underline">
                        Open Intelligence Studio &rarr;
                      </Link>
                    </div>
                  </div>
                  <p className="mt-1 hidden text-base font-bold leading-snug text-ink lg:block">
                    {narrative.headline}
                  </p>

                  {/* 3 Concise Story Chapters */}
                  <div className="mt-3.5 grid gap-3 sm:grid-cols-3">
                    {(narrative.chapters || []).map((ch) => (
                      <div key={ch.tag} className="rounded-2xl border border-stone-200/70 bg-paper/75 p-3.5">
                        <div className="text-[10px] font-bold uppercase tracking-wider text-forest">{ch.tag}</div>
                        <div className="mt-1 text-xs font-bold leading-snug text-ink">{ch.title}</div>
                        <p className="mt-1 text-[11px] leading-relaxed text-stone-600">{ch.body}</p>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Expandable 5-Pillar Financial Health Breakdown */}
              {showHealthPillars && (
                <div className="mt-5 grid gap-3 border-t border-stone-200/80 pt-4 sm:grid-cols-5">
                  {health.pillars.map((p) => (
                    <div key={p.key} className="rounded-xl bg-paper p-3">
                      <div className="flex items-center justify-between text-xs font-bold text-ink">
                        <span>{p.label}</span>
                        <span className="tabular-nums text-forest">{p.score}/{p.max}</span>
                      </div>
                      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-stone-200">
                        <div
                          className="h-full rounded-full bg-forest transition-all duration-500"
                          style={{ width: `${p.pct}%` }}
                        />
                      </div>
                      <p className="mt-1.5 text-[11px] leading-snug text-stone-500">{p.note}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* SECTION 2: SAFE TO SPEND HERO + INLINE RESTOCK CHECK + TODAY'S PULSE */}
          <div className="grid gap-5 lg:grid-cols-12">
            <div className="hero-emerald rounded-3xl p-6 text-white shadow-soft lg:col-span-7">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-bold uppercase tracking-wider text-emerald-200">
                  Estimated {t("dashboard.safeToSpend")}
                </span>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full border border-white/20 bg-white/10 px-3 py-1 text-[11px] font-semibold text-emerald-50 tabular-nums">
                    Actual Cash &amp; M-Pesa in Shop: {formatMoney(wc.available_cash_minor, curr)}
                  </span>
                  <Link
                    href="/app/analytics"
                    className="rounded-full bg-white/15 px-3 py-1 text-[11px] font-semibold text-white hover:bg-white/25"
                  >
                    Reserve Rules &rarr;
                  </Link>
                </div>
              </div>
              <div className="mt-2 text-4xl font-extrabold tracking-tight tabular-nums">
                {formatMoney(wc.safe_to_spend_on_stock_minor, curr)}
              </div>
              <p className="mt-1.5 flex items-start gap-1.5 text-xs text-emerald-100/95">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-200" />
                <span>{wc.not_physical_cash_notice || t("dashboard.safeToSpendSub")}</span>
              </p>

              {/* Plain-language Working Capital Formula Breakdown */}
              <div className="mt-5 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                <div className="rounded-2xl bg-white/10 p-3 backdrop-blur-sm">
                  <div className="text-[11px] text-emerald-100">Actual Cash &amp; M-Pesa</div>
                  <div className="mt-1 text-sm font-bold tabular-nums">{formatMoney(wc.available_cash_minor, curr)}</div>
                </div>
                <div className="rounded-2xl bg-white/10 p-3 backdrop-blur-sm">
                  <div className="text-[11px] text-emerald-100">+ Eligible Credit ({wc.policy.receivable_eligibility_pct}%)</div>
                  <div className="mt-1 text-sm font-bold tabular-nums">{formatMoney(wc.eligible_receivables_minor, curr)}</div>
                  {(wc.overdue_receivables_minor || 0) > 0 && (
                    <div className="mt-0.5 text-[10px] text-amber-200">
                      {formatMoney(wc.overdue_receivables_minor, curr)} overdue/disputed (0%)
                    </div>
                  )}
                </div>
                <div className="rounded-2xl bg-white/10 p-3 backdrop-blur-sm">
                  <div className="text-[11px] text-emerald-100">&minus; Bills Due ({wc.policy.payable_window_days}d)</div>
                  <div className="mt-1 text-sm font-bold tabular-nums text-amber-200">
                    {formatMoney(wc.immediate_obligations_minor, curr)}
                  </div>
                  <div className="mt-0.5 text-[10px] text-emerald-100/80">
                    {(wc.included_obligations || []).length} bill{(wc.included_obligations || []).length === 1 ? "" : "s"} included
                  </div>
                </div>
                <div className="rounded-2xl bg-white/10 p-3 backdrop-blur-sm">
                  <div className="text-[11px] text-emerald-100">&minus; Safety Reserve</div>
                  <div className="mt-1 text-sm font-bold tabular-nums text-amber-200">
                    {formatMoney(wc.protected_reserves_minor, curr)}
                  </div>
                  <div className="mt-0.5 text-[10px] text-emerald-100/80">
                    {wc.policy.protected_reserve_pct}% buffer{wc.fixed_reserve_minor > 0 ? ` + ${formatMoney(wc.fixed_reserve_minor, curr)}` : ""}
                  </div>
                </div>
              </div>

              {/* Quick Inline What-If Stock Order Check */}
              <div className="mt-4 rounded-2xl border border-white/15 bg-black/15 px-4 py-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-emerald-100">
                    Quick Check: What if I order{" "}
                    <strong className="text-white tabular-nums">{formatMoney(simSpendMinor, curr)}</strong> in stock today?
                  </span>
                  {simSpendMinor > 0 && (
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                        remainingSafeAfterOrder >= 0
                          ? "bg-emerald-400/25 text-emerald-100"
                          : remainingCashAfterOrder >= 0
                          ? "bg-amber-400/25 text-amber-100"
                          : "bg-red-500/35 text-red-100"
                      }`}
                    >
                      {remainingSafeAfterOrder >= 0
                        ? `Safe · ${formatMoney(remainingSafeAfterOrder, curr)} buffer left`
                        : remainingCashAfterOrder >= 0
                        ? `Tight · dips into bills/reserve by ${formatMoney(Math.abs(remainingSafeAfterOrder), curr)}`
                        : `Not enough cash · short by ${formatMoney(Math.abs(remainingCashAfterOrder), curr)}`}
                    </span>
                  )}
                </div>
                <input
                  type="range"
                  min={0}
                  max={maxSimKes}
                  step={500}
                  value={simSpendKes}
                  onChange={(e) => setSimSpendKes(Number(e.target.value))}
                  aria-label="Test planned stock order amount"
                  className="range-slider mt-2 w-full"
                />
              </div>

              {/* Expandable Itemized Calculation & Included Supplier Bills */}
              <div className="mt-3">
                <button
                  type="button"
                  onClick={() => setShowAwcDetails((prev) => !prev)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-white/10 px-3 py-1.5 text-xs font-semibold text-emerald-50 hover:bg-white/20"
                >
                  {showAwcDetails ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                  {showAwcDetails ? "Hide exact breakdown & bills" : "See exact calculation & bills included"}
                </button>

                {showAwcDetails && (
                  <div className="mt-3 space-y-3 rounded-2xl border border-white/15 bg-black/20 p-4 text-xs text-emerald-50">
                    <div>
                      <div className="font-bold text-emerald-200">1. Customer Credit Breakdown</div>
                      <div className="mt-1 grid gap-1 sm:grid-cols-2">
                        <div>
                          Non-overdue credit:{" "}
                          <strong className="tabular-nums">{formatMoney(wc.current_receivables_minor, curr)}</strong>{" "}
                          &times; {wc.policy.receivable_eligibility_pct}% ={" "}
                          <strong className="tabular-nums">{formatMoney(wc.eligible_receivables_minor, curr)}</strong>
                        </div>
                        <div>
                          Overdue ({formatMoney(wc.overdue_only_receivables_minor || 0, curr)}) &amp; Disputed (
                          {formatMoney(wc.disputed_receivables_minor || 0, curr)}): <strong>0% counted</strong>
                        </div>
                      </div>
                    </div>

                    <div className="border-t border-white/10 pt-2.5">
                      <div className="font-bold text-emerald-200">
                        2. Supplier Bills Deducted (Due within {wc.policy.payable_window_days} days or already overdue)
                      </div>
                      {(wc.included_obligations || []).length === 0 ? (
                        <p className="mt-1 text-emerald-100/80">
                          No supplier bills due within the next {wc.policy.payable_window_days} days.
                        </p>
                      ) : (
                        <ul className="mt-1.5 space-y-1">
                          {wc.included_obligations.map((bill) => (
                            <li
                              key={bill.invoice_id}
                              className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white/10 px-2.5 py-1.5"
                            >
                              <span>
                                <strong>{bill.supplier_name}</strong> ({bill.invoice_number}) · Due {bill.due_date}
                                {bill.is_overdue && (
                                  <span className="ml-1.5 rounded bg-amber-300/25 px-1.5 py-0.5 text-[10px] font-bold text-amber-200">
                                    OVERDUE
                                  </span>
                                )}
                              </span>
                              <span className="font-bold text-amber-200 tabular-nums">
                                &minus;{formatMoney(bill.unpaid_minor, curr)}
                              </span>
                            </li>
                          ))}
                        </ul>
                      )}
                      {(wc.later_obligations_minor || 0) > 0 && (
                        <p className="mt-1.5 text-[11px] text-emerald-100/80">
                          Additional {wc.later_obligations_count} bill(s) totaling{" "}
                          {formatMoney(wc.later_obligations_minor, curr)} are due after {wc.policy.payable_window_days} days and not deducted yet.
                        </p>
                      )}
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Today's Cash Movement + Money Composition Visual */}
            <div className="card flex flex-col justify-between p-6 lg:col-span-5">
              <div>
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-stone-500">
                    Today&apos;s Pulse ({todayStats.date})
                  </span>
                  <span className="rounded-full bg-paper px-2.5 py-0.5 text-[11px] font-semibold text-stone-600">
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

                <div className="mt-4 flex items-center justify-between border-t border-stone-200/80 pt-3">
                  <span className="text-xs font-semibold text-stone-500">Today&apos;s Net Cash Change</span>
                  <span className="text-lg font-extrabold text-ink tabular-nums">
                    {formatMoney(todayStats.net_cash_movement_minor, curr, { showPlus: true })}
                  </span>
                </div>
              </div>

              {moneyComp && (
                <div className="mt-5 border-t border-stone-200/80 pt-4">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-bold text-ink">Where Money Went (30 Days)</span>
                    <Link href="/app/expenses" className="text-[11px] font-bold text-forest hover:underline">
                      Details &rarr;
                    </Link>
                  </div>
                  <MoneyCompositionBar slices={moneyComp.slices} currency={curr} compact />
                </div>
              )}
            </div>
          </div>

          {/* SECTION 3: VISUAL DATA ANALYTICS ROW — 14-DAY ML FORECAST + SMART SIGNALS */}
          {forecast && (
            <div className="grid gap-5 lg:grid-cols-12">
              <div className="card p-5 sm:p-6 lg:col-span-7">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <TrendingUp className="h-4 w-4 text-forest" />
                      <h2 className="text-base font-bold text-ink">14-Day Cash Trajectory &amp; Forecast</h2>
                    </div>
                    <p className="mt-0.5 text-xs text-stone-500">{forecast.headline}</p>
                  </div>
                  <Link
                    href="/app/analytics"
                    className="rounded-lg bg-forest-soft px-3 py-1.5 text-xs font-bold text-forest hover:bg-emerald-100/80"
                  >
                    Simulate Scenarios &rarr;
                  </Link>
                </div>

                <div className="mt-4">
                  <CashTrajectoryChart
                    history={forecast.history}
                    forecast={forecast.forecast}
                    reserveFloorMinor={forecast.reserve_floor_minor}
                    currency={curr}
                    height={235}
                  />
                </div>

                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-stone-100 pt-3 text-[11px] text-stone-500">
                  <div className="flex flex-wrap items-center gap-4">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-0.5 w-4 bg-forest" /> Actual Cash
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-0.5 w-4 border-t-2 border-dashed border-emerald-600" /> Projected (80% band)
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-0.5 w-4 border-t-2 border-dashed border-amber-600" /> Safety Reserve
                    </span>
                  </div>
                  <span className="tabular-nums font-semibold text-ink">
                    Low point: {formatMoney(forecast.lowest_projected_cash_minor, curr)} ({forecast.lowest_cash_date})
                  </span>
                </div>
              </div>

              {/* Smart ML Signals Panel: Stockout Countdowns, Anomalies & Credit Scores */}
              <div className="card flex flex-col justify-between p-5 sm:p-6 lg:col-span-5">
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Activity className="h-4 w-4 text-forest" />
                      <h2 className="text-base font-bold text-ink">Smart Shop Signals</h2>
                    </div>
                    <Link href="/app/analytics" className="text-xs font-bold text-forest hover:underline">
                      All Insights &rarr;
                    </Link>
                  </div>

                  {/* Predicted Stockouts */}
                  <div>
                    <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-stone-500">
                      <Clock className="h-3.5 w-3.5 text-amber-600" /> Predicted Stockouts (By Sales Pace)
                    </div>
                    {urgentStockouts.length === 0 ? (
                      <div className="mt-2 rounded-xl bg-emerald-50/70 px-3 py-2.5 text-xs text-emerald-900">
                        No fast-selling products are projected to run out in the next 7 days.
                      </div>
                    ) : (
                      <div className="mt-2 space-y-2">
                        {urgentStockouts.slice(0, 3).map((item) => (
                          <div
                            key={item.product_id}
                            className="flex items-center justify-between gap-2 rounded-xl border border-stone-200/80 bg-paper px-3 py-2 text-xs"
                          >
                            <div className="min-w-0">
                              <div className="truncate font-bold text-ink">{item.name}</div>
                              <div className="text-[11px] text-stone-500">
                                {item.quantity_on_hand} {item.unit} left · ~{item.daily_velocity}/day · Reorder {item.recommended_reorder_qty}
                              </div>
                            </div>
                            <span className="shrink-0 rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-bold text-amber-900 tabular-nums">
                              ~{item.predicted_days_until_stockout}d left
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Automated Anomaly Checks */}
                  <div>
                    <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-stone-500">
                      <ShieldAlert className="h-3.5 w-3.5 text-forest" /> Pattern &amp; Leak Watch
                    </div>
                    {anomalies.length === 0 ? (
                      <div className="mt-2 rounded-xl bg-paper px-3 py-2.5 text-xs text-stone-600">
                        Spending, sales rhythm, and cash counts are tracking cleanly within your normal range.
                      </div>
                    ) : (
                      <div className="mt-2 space-y-2">
                        {anomalies.slice(0, 2).map((a) => (
                          <div
                            key={a.code}
                            className={`rounded-xl border px-3 py-2.5 text-xs ${
                              a.severity === "alert"
                                ? "border-red-200 bg-red-50/70 text-red-950"
                                : a.severity === "watch"
                                ? "border-amber-200 bg-amber-50/70 text-amber-950"
                                : "border-emerald-200 bg-emerald-50/70 text-emerald-950"
                            }`}
                          >
                            <div className="font-bold">{a.title}</div>
                            <div className="mt-0.5 text-[11px] opacity-90">{a.explanation}</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Top Credit Score Watch */}
                  {customerScores.length > 0 && (
                    <div>
                      <div className="flex items-center justify-between text-[11px] font-bold uppercase tracking-wider text-stone-500">
                        <span>Credit Reliability Watch</span>
                        <Link href="/app/customers" className="font-semibold normal-case text-forest hover:underline">
                          Open Credit Book
                        </Link>
                      </div>
                      <div className="mt-2 space-y-1.5">
                        {customerScores.slice(0, 2).map((c) => (
                          <div key={c.customer_id} className="flex items-center justify-between rounded-xl bg-paper px-3 py-2 text-xs">
                            <div className="min-w-0">
                              <div className="truncate font-bold text-ink">{c.customer_name}</div>
                              <div className="truncate text-[11px] text-stone-500">{c.summary}</div>
                            </div>
                            <span
                              className={`ml-2 shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-bold tabular-nums ${
                                c.tier === "reliable"
                                  ? "bg-emerald-100 text-emerald-800"
                                  : c.tier === "watch"
                                  ? "bg-amber-100 text-amber-900"
                                  : "bg-red-100 text-red-800"
                              }`}
                            >
                              {c.score}/100
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* SECTION 4: ALL 4 KEY FINANCIAL FIGURES (Nothing Removed) */}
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

          {/* SECTION 5: PAYMENT ACCOUNTS + PROFIT VS PERSONAL DRAWINGS */}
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
                    className="flex items-center justify-between rounded-xl border border-stone-200/75 bg-paper px-4 py-3"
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

          {/* SECTION 6: PRIORITIZED ACTIONS + RECENT ACTIVITY */}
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
                    <div key={r.id} className="rounded-xl border border-stone-200/80 bg-paper p-4">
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
                        <div className="shrink-0 text-right">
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
