"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  HandCoins,
  PackageCheck,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Split,
  TrendingUp,
  Wallet,
} from "lucide-react";
import PublicNavbar from "@/components/layout/PublicNavbar";
import PublicFooter from "@/components/layout/PublicFooter";
import HealthScoreRing from "@/components/ui/HealthScoreRing";
import CashTrajectoryChart from "@/components/ui/CashTrajectoryChart";
import MoneyCompositionBar from "@/components/ui/MoneyCompositionBar";
import { useApp } from "@/lib/authContext";
import { apiRequest } from "@/lib/api";
import { formatMoney } from "@/lib/money";

const PILLARS = [
  {
    icon: Wallet,
    title: "Know what is safe to spend on stock",
    desc: "Stop guessing at the wholesaler. DukaPilot separates your actual Cash & M-Pesa from your Safe-to-Spend budget after deducting due supplier bills and a safety reserve.",
  },
  {
    icon: Split,
    title: "Separate shop money from home spending",
    desc: "Record personal withdrawals separately from rent, power, and wages. Your shop profit stays honest even when family needs come out of the drawer.",
  },
  {
    icon: HandCoins,
    title: "Collect customer credit faster",
    desc: "Every credit customer gets a clear reliability score, overdue alerts, printable statements, and partial repayment tracking across cash and M-Pesa.",
  },
  {
    icon: PackageCheck,
    title: "Spot stockouts and slow shelves early",
    desc: "DukaPilot watches your sales pace to warn which fast movers will run out next week, how many units to reorder, and which slow items are trapping cash.",
  },
];

const INTELLIGENCE_STORIES = [
  {
    icon: TrendingUp,
    eyebrow: "14-Day Cash Outlook",
    title: "See a cash squeeze before supplier day arrives",
    desc: "Instead of only looking backward at last month, DukaPilot projects your next 14 days of cash using your daily rhythm, upcoming supplier due dates, and likely credit repayments.",
  },
  {
    icon: Clock,
    eyebrow: "Shelf Velocity & Reorder Timing",
    title: "Know what runs out before customers walk away",
    desc: "Tracks how fast each item sells week over week, counts down days left on the shelf, and calculates an exact 14-day reorder quantity that fits your working-capital budget.",
  },
  {
    icon: Activity,
    eyebrow: "Quiet Anomaly & Leak Watch",
    title: "Catch unusual spending spikes and till drift early",
    desc: "Automatically compares daily expenses, sales swings, personal withdrawals, and cash counts against your shop's normal rhythm—flagging leaks gently in plain language.",
  },
];

const ROUTINE = [
  {
    step: "01",
    when: "During the day",
    title: "Record in 5 seconds — even on weak internet",
    desc: "Tap to log cash sales, M-Pesa receipts, expenses, or credit sales on any smartphone. Keep your existing notebook or till if you prefer.",
  },
  {
    step: "02",
    when: "At shop close",
    title: "1-minute cash & M-Pesa count check",
    desc: "Enter what is physically in your cash box and M-Pesa till. DukaPilot instantly flags missing shillings before leaks add up.",
  },
  {
    step: "03",
    when: "Before restocking",
    title: "Read your shop's story & restock safely",
    desc: "Test a stock order with the built-in What-If slider, check due supplier bills, and reorder fast movers with confidence.",
  },
];

export default function HomePage() {
  const { demoSignIn } = useApp();
  const router = useRouter();
  const [openingDemo, setOpeningDemo] = useState(false);
  const [storyData, setStoryData] = useState(null);
  const [loadingStory, setLoadingStory] = useState(true);
  const [previewTab, setPreviewTab] = useState("story"); // "story" | "figures"

  useEffect(() => {
    let alive = true;
    apiRequest("/public/demo-story")
      .then((data) => {
        if (alive) setStoryData(data);
      })
      .catch(() => {
        // Fallback to basic snapshot if needed
        return apiRequest("/public/demo-snapshot")
          .then((fallback) => {
            if (alive) setStoryData(fallback);
          })
          .catch(() => {
            if (alive) setStoryData(null);
          });
      })
      .finally(() => {
        if (alive) setLoadingStory(false);
      });
    return () => {
      alive = false;
    };
  }, []);

  async function handleTryDemo() {
    setOpeningDemo(true);
    try {
      await demoSignIn("owner");
      router.push("/app");
    } finally {
      setOpeningDemo(false);
    }
  }

  const curr = storyData?.currency || "KES";
  const health = storyData?.health;
  const narrative = storyData?.story;
  const forecast = storyData?.cash_forecast;
  const moneyComp = storyData?.money_composition;
  const topStockout = storyData?.urgent_stockouts?.[0];

  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <PublicNavbar />

      {/* Hero Section — Calm Editorial Story-First Layout */}
      <section className="relative overflow-hidden border-b border-stone-200/80 bg-white">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-80 opacity-60"
          style={{
            background: "radial-gradient(60% 100% at 75% 0%, #E6F4EE 0%, rgba(255,255,255,0) 72%)",
          }}
        />
        <div className="relative mx-auto grid max-w-6xl items-center gap-10 px-5 py-12 sm:px-6 lg:grid-cols-12 lg:py-16">
          <div className="lg:col-span-5">
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-200/80 bg-forest-soft px-3.5 py-1.5 text-xs font-bold text-forest">
              <Sparkles className="h-3.5 w-3.5" />
              <span>Financial clarity &amp; smart forecasting for independent shops</span>
            </div>
            <h1 className="mt-5 text-4xl font-extrabold leading-[1.1] tracking-tight text-ink sm:text-[2.85rem]">
              Read your shop&apos;s story every morning. Restock without guessing.
            </h1>
            <p className="mt-5 text-base leading-7 text-stone-600">
              DukaPilot turns daily cash, M-Pesa, stock, customer credit, and supplier bills into one clear visual story—showing your real shop health, 14-day cash outlook, and exactly how much is safe to spend on new stock.
            </p>

            <div className="mt-7 flex flex-wrap items-center gap-3">
              <Link href="/register" className="btn-primary px-6 py-3.5 text-sm sm:text-base">
                Start Free — Set Up Your Shop
                <ArrowRight className="h-4 w-4" />
              </Link>
              <button
                type="button"
                onClick={handleTryDemo}
                disabled={openingDemo}
                className="btn-secondary px-5 py-3.5 text-sm sm:text-base"
              >
                {openingDemo ? "Opening Demo Shop..." : "Explore Live Demo Shop"}
              </button>
            </div>

            <div className="mt-7 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs font-medium text-stone-500">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Works offline on any phone
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" /> English &amp; Kiswahili
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Zero accounting jargon
              </span>
            </div>
          </div>

          {/* Live Ledger-Powered Visual Storytelling Preview Card */}
          <div className="lg:col-span-7">
            <div className="rounded-3xl border border-stone-200/90 bg-paper p-4 shadow-elevated sm:p-6">
              {loadingStory ? (
                <div className="space-y-4 animate-pulse">
                  <div className="flex items-center justify-between border-b border-stone-200 pb-4">
                    <div className="space-y-2">
                      <div className="h-3 w-28 rounded bg-stone-200" />
                      <div className="h-5 w-52 rounded bg-stone-200" />
                    </div>
                    <div className="h-8 w-36 rounded-xl bg-stone-200" />
                  </div>
                  <div className="h-32 rounded-2xl bg-forest/15" />
                  <div className="h-40 rounded-2xl bg-white border border-stone-200" />
                  <div className="h-14 rounded-2xl bg-white border border-stone-200" />
                </div>
              ) : storyData ? (
                <>
                  {/* Card Top Bar + Story vs Figures Toggle */}
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-200/80 pb-3.5">
                    <div>
                      <div className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-forest">
                        <span className="inline-block h-2 w-2 rounded-full bg-emerald-500" />
                        Live Demo Shop · Real Ledger Data
                      </div>
                      <div className="mt-0.5 text-sm font-bold text-ink">
                        {storyData.business_name} · {storyData.location}
                      </div>
                    </div>
                    <div className="inline-flex rounded-xl border border-stone-200 bg-white p-0.5 text-xs font-semibold">
                      <button
                        type="button"
                        onClick={() => setPreviewTab("story")}
                        className={`rounded-lg px-3 py-1.5 transition ${
                          previewTab === "story" ? "bg-forest text-white shadow-sm" : "text-stone-600 hover:text-ink"
                        }`}
                      >
                        Story &amp; Outlook
                      </button>
                      <button
                        type="button"
                        onClick={() => setPreviewTab("figures")}
                        className={`rounded-lg px-3 py-1.5 transition ${
                          previewTab === "figures" ? "bg-forest text-white shadow-sm" : "text-stone-600 hover:text-ink"
                        }`}
                      >
                        Key Figures
                      </button>
                    </div>
                  </div>

                  {previewTab === "story" ? (
                    <div className="mt-4 space-y-4">
                      {/* Health Score Ring + Plain-Language Story Headline */}
                      <div className="hero-emerald rounded-2xl p-5 text-white">
                        <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
                          {health && (
                            <HealthScoreRing
                              score={health.score}
                              rating={health.rating}
                              size={88}
                              strokeWidth={7}
                              darkBg
                            />
                          )}
                          <div className="min-w-0 flex-1">
                            <div className="text-[11px] font-bold uppercase tracking-wider text-emerald-200">
                              Today&apos;s Shop Story
                            </div>
                            <p className="mt-1 text-sm font-semibold leading-relaxed text-white sm:text-[15px]">
                              {narrative?.headline || `Safe to spend ${formatMoney(storyData.safe_to_spend_on_stock_minor, curr)} on stock today.`}
                            </p>
                            <div className="mt-3 flex flex-wrap gap-2 text-[11px]">
                              <span className="rounded-full bg-white/15 px-2.5 py-1 font-semibold tabular-nums">
                                Actual Cash: {formatMoney(storyData.available_cash_minor, curr)}
                              </span>
                              <span className="rounded-full bg-emerald-400/20 px-2.5 py-1 font-bold text-emerald-100 tabular-nums">
                                Safe to Restock: {formatMoney(storyData.safe_to_spend_on_stock_minor, curr)}
                              </span>
                            </div>
                          </div>
                        </div>
                      </div>

                      {/* Visual 14-Day Cash Trajectory (Past 7d Actual + Next 7d ML Forecast) */}
                      {forecast && (
                        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
                          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <div className="text-xs font-bold text-ink">Cash Trajectory &amp; 7-Day Forecast</div>
                              <div className="text-[11px] text-stone-500">{forecast.headline}</div>
                            </div>
                            <span
                              className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                                forecast.verdict === "safe"
                                  ? "bg-emerald-50 text-emerald-700"
                                  : forecast.verdict === "caution"
                                  ? "bg-amber-50 text-amber-800"
                                  : "bg-red-50 text-red-700"
                              }`}
                            >
                              {forecast.verdict === "safe" ? "Buffer Healthy" : forecast.verdict === "caution" ? "Watch Buffer" : "Cash Risk"}
                            </span>
                          </div>
                          <CashTrajectoryChart
                            history={forecast.history}
                            forecast={forecast.forecast}
                            reserveFloorMinor={forecast.reserve_floor_minor}
                            currency={curr}
                            height={155}
                            compact
                          />
                        </div>
                      )}

                      {/* Where Every Shilling Went (Visual Flow Bar) */}
                      {moneyComp && (
                        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
                          <div className="mb-2.5 flex items-center justify-between">
                            <span className="text-xs font-bold text-ink">Where Money Flowed (30 Days)</span>
                            <span className="text-[11px] text-stone-500">Personal drawings kept separate</span>
                          </div>
                          <MoneyCompositionBar slices={moneyComp.slices} currency={curr} compact />
                        </div>
                      )}

                      {/* Live Predictive Callout Strip */}
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-amber-200/80 bg-amber-50/75 px-4 py-3 text-xs text-amber-950">
                        <div className="min-w-0 flex-1">
                          <span className="font-bold">
                            {topStockout ? "Stockout Watch: " : "Top Insight: "}
                          </span>
                          {topStockout
                            ? `${topStockout.name} has ~${topStockout.predicted_days_until_stockout} days left (${topStockout.daily_velocity} ${topStockout.unit}/day) — reorder ~${topStockout.recommended_reorder_qty} ${topStockout.unit}.`
                            : storyData.top_action}
                        </div>
                        <button
                          type="button"
                          onClick={handleTryDemo}
                          className="shrink-0 font-bold text-forest hover:underline"
                        >
                          Open Full App &rarr;
                        </button>
                      </div>
                    </div>
                  ) : (
                    /* Key Figures Tab — All Exact Real Ledger Numbers Preserved */
                    <div className="mt-4 space-y-4">
                      <div className="hero-emerald rounded-2xl p-5 text-white">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="text-xs font-semibold uppercase tracking-wide text-emerald-100">
                            Estimated Safe to Spend on Next Stock Order
                          </div>
                          <span className="rounded-full bg-white/15 px-2.5 py-0.5 text-[11px] font-semibold tabular-nums">
                            Actual Cash: {formatMoney(storyData.available_cash_minor, curr)}
                          </span>
                        </div>
                        <div className="mt-1.5 text-3xl font-extrabold tabular-nums">
                          {formatMoney(storyData.safe_to_spend_on_stock_minor, curr)}
                        </div>
                        <p className="mt-2 text-xs leading-relaxed text-emerald-100/90">
                          Cash &amp; M-Pesa ({formatMoney(storyData.available_cash_minor, curr)}) + eligible credit &minus;{" "}
                          {formatMoney(storyData.immediate_obligations_minor, curr)} bills due soon &minus;{" "}
                          {formatMoney(storyData.protected_reserves_minor, curr)} safety reserve.
                        </p>
                      </div>

                      <div className="grid grid-cols-2 gap-3">
                        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
                          <div className="text-xs font-medium text-stone-500">Money Received Today</div>
                          <div className="mt-1 text-xl font-bold text-ink tabular-nums">
                            {formatMoney(storyData.today_received_minor, curr)}
                          </div>
                          <div className="mt-1 text-[11px] font-medium text-emerald-700">Cash &amp; M-Pesa combined</div>
                        </div>
                        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
                          <div className="text-xs font-medium text-stone-500">Customers Owe You</div>
                          <div className="mt-1 text-xl font-bold text-red-700 tabular-nums">
                            {formatMoney(storyData.outstanding_receivables_minor, curr)}
                          </div>
                          <div className="mt-1 text-[11px] font-medium text-red-600">
                            {formatMoney(storyData.overdue_receivables_minor, curr)} overdue (0% counted)
                          </div>
                        </div>
                        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
                          <div className="text-xs font-medium text-stone-500">Shop Profit (30 days)</div>
                          <div
                            className={`mt-1 text-xl font-bold tabular-nums ${
                              storyData.net_operating_result_minor >= 0 ? "text-ink" : "text-red-700"
                            }`}
                          >
                            {formatMoney(storyData.net_operating_result_minor, curr)}
                          </div>
                          <div className="mt-1 text-[11px] text-stone-500">After stock cost &amp; expenses</div>
                        </div>
                        <div className="rounded-2xl border border-stone-200/80 bg-white p-4">
                          <div className="text-xs font-medium text-stone-500">Personal Withdrawals</div>
                          <div className="mt-1 text-xl font-bold text-amber-800 tabular-nums">
                            {formatMoney(storyData.personal_withdrawals_minor, curr)}
                          </div>
                          <div className="mt-1 text-[11px] text-stone-500">Tracked separately from profit</div>
                        </div>
                      </div>

                      <div className="rounded-2xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-xs text-amber-950">
                        <span className="font-bold">Next Action:</span> {storyData.top_action}
                      </div>
                    </div>
                  )}
                </>
              ) : (
                <div className="py-10 text-center space-y-3">
                  <div className="text-sm font-bold text-ink">Explore DukaPilot Live</div>
                  <p className="text-xs text-stone-600">
                    Step inside the live interactive shop workspace to see real balances, safe restocking budgets, and forecasts.
                  </p>
                  <button type="button" onClick={handleTryDemo} className="btn-primary text-xs">
                    Open Live Demo Shop
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* New Section: Quiet Intelligence Working Behind the Scenes */}
      <section className="mx-auto max-w-6xl px-5 py-16 sm:px-6">
        <div className="max-w-2xl">
          <div className="text-xs font-bold uppercase tracking-widest text-forest">
            Smart Insights Without Spreadsheets
          </div>
          <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-ink">
            Numbers tell you what happened. DukaPilot tells you what comes next.
          </h2>
          <p className="mt-3 text-base text-stone-600">
            In the background, DukaPilot studies your shop&apos;s own sales rhythm, stock pace, customer habits, and upcoming bills to give you calm, early answers—never black-box guesses.
          </p>
        </div>

        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {INTELLIGENCE_STORIES.map((item) => {
            const Icon = item.icon;
            return (
              <div key={item.title} className="card-interactive flex flex-col justify-between p-6">
                <div>
                  <div className="flex items-center justify-between">
                    <div className="inline-flex rounded-2xl bg-forest-soft p-3 text-forest">
                      <Icon className="h-5 w-5" />
                    </div>
                    <span className="text-[11px] font-bold uppercase tracking-wider text-stone-400">
                      {item.eyebrow}
                    </span>
                  </div>
                  <h3 className="mt-4 text-lg font-bold text-ink">{item.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-stone-600">{item.desc}</p>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* The 4 Core Shop Problems Solved */}
      <section className="border-t border-stone-200/80 bg-white">
        <div className="mx-auto max-w-6xl px-5 py-16 sm:px-6">
          <div className="max-w-2xl">
            <div className="text-xs font-bold uppercase tracking-widest text-forest">Why shop owners switch</div>
            <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-ink">
              Four everyday money leaks, solved in one calm workspace.
            </h2>
          </div>

          <div className="mt-10 grid gap-5 sm:grid-cols-2">
            {PILLARS.map((p) => {
              const Icon = p.icon;
              return (
                <div key={p.title} className="card-interactive p-6">
                  <div className="inline-flex rounded-2xl bg-forest-soft p-3 text-forest">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="mt-4 text-lg font-bold text-ink">{p.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-stone-600">{p.desc}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* How It Fits Into Your Day */}
      <section className="border-y border-stone-200/80 bg-paper">
        <div className="mx-auto max-w-6xl px-5 py-16 sm:px-6">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="max-w-xl">
              <div className="text-xs font-bold uppercase tracking-widest text-forest">Built for busy counters</div>
              <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-ink">
                Simple enough for any phone. Accurate enough for an accountant.
              </h2>
            </div>
            <Link href="/how-it-works" className="text-sm font-bold text-forest hover:underline">
              See full daily workflow &rarr;
            </Link>
          </div>

          <div className="mt-10 grid gap-6 md:grid-cols-3">
            {ROUTINE.map((r) => (
              <div key={r.step} className="card p-6">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-forest">{r.when}</span>
                  <span className="text-sm font-extrabold text-stone-300">{r.step}</span>
                </div>
                <h3 className="mt-3 text-lg font-bold text-ink">{r.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-stone-600">{r.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Plain-Language Promise Strip */}
      <section className="mx-auto max-w-6xl px-5 py-16 sm:px-6">
        <div className="hero-emerald grid gap-6 rounded-3xl p-8 text-white shadow-soft sm:p-12 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-8">
            <h2 className="text-2xl font-extrabold tracking-tight sm:text-3xl">
              &ldquo;Before DukaPilot, I only knew what was in the drawer — now I see my shop&apos;s real health, next week&apos;s cash outlook, and exactly what is safe to restock.&rdquo;
            </h2>
            <p className="mt-3 text-sm text-emerald-100/90">
              Start on the Free plan today or step directly into our interactive Nairobi minimart demo to explore live forecasts, cash count checks, and grounded insights.
            </p>
          </div>
          <div className="flex flex-col gap-3 lg:col-span-4">
            <button
              type="button"
              onClick={handleTryDemo}
              disabled={openingDemo}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-white px-5 py-3.5 text-sm font-bold text-forest shadow-sm transition hover:bg-emerald-50"
            >
              {openingDemo ? "Opening Demo..." : "Try Live Demo Shop Now"}
              <ArrowRight className="h-4 w-4" />
            </button>
            <Link
              href="/register"
              className="inline-flex items-center justify-center rounded-xl border border-white/30 px-5 py-3 text-sm font-semibold text-white transition hover:bg-white/10"
            >
              Create Your Free Shop Account
            </Link>
          </div>
        </div>

        {/* Highlights row */}
        <div className="mt-10 grid gap-4 sm:grid-cols-3">
          <div className="card flex items-start gap-3 p-5">
            <Smartphone className="mt-0.5 h-5 w-5 shrink-0 text-forest" />
            <div>
              <div className="text-sm font-bold text-ink">Offline-Ready Phone App</div>
              <p className="mt-1 text-xs text-stone-600">Record sales even when network drops. Entries sync automatically without duplicates when signal returns.</p>
            </div>
          </div>
          <div className="card flex items-start gap-3 p-5">
            <ClipboardCheck className="mt-0.5 h-5 w-5 shrink-0 text-forest" />
            <div>
              <div className="text-sm font-bold text-ink">11 Ready-to-Share Reports</div>
              <p className="mt-1 text-xs text-stone-600">Export clean PDF &amp; Excel statements for partners, suppliers, or your accountant in one click.</p>
            </div>
          </div>
          <div className="card flex items-start gap-3 p-5">
            <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-forest" />
            <div>
              <div className="text-sm font-bold text-ink">Your Shop Data Stays Yours</div>
              <p className="mt-1 text-xs text-stone-600">Strict shop privacy, role permissions for staff, and full data export whenever you need it.</p>
            </div>
          </div>
        </div>
      </section>

      <PublicFooter />
    </div>
  );
}
