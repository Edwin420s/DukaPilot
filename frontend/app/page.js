"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  HandCoins,
  PackageCheck,
  ShieldCheck,
  Smartphone,
  Split,
  Wallet,
} from "lucide-react";
import PublicNavbar from "@/components/layout/PublicNavbar";
import PublicFooter from "@/components/layout/PublicFooter";
import { useApp } from "@/lib/authContext";
import { apiRequest } from "@/lib/api";
import { formatMoney } from "@/lib/money";

const PILLARS = [
  {
    icon: Wallet,
    title: "Know what is safe to spend on stock",
    desc: "Stop guessing at the wholesaler. DukaPilot subtracts upcoming supplier bills and a safety reserve from your cash and M-Pesa so you know your real restocking budget.",
  },
  {
    icon: Split,
    title: "Separate shop money from home spending",
    desc: "Record personal withdrawals separately from rent, power, and wages. Your shop profit stays honest even when family needs come out of the drawer.",
  },
  {
    icon: HandCoins,
    title: "Collect customer credit faster",
    desc: "Track every credit sale, partial repayment, and overdue balance in one clear customer book — with printable statements and friendly payment reminders.",
  },
  {
    icon: PackageCheck,
    title: "Spot slow stock and low shelves early",
    desc: "See which products bring the highest profit, which items are about to run out, and how much cash is tied up in stock that isn't moving.",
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
    desc: "Enter what is physically in your cash box and M-Pesa till. DukaPilot instantly flags any missing shillings before leaks add up.",
  },
  {
    step: "03",
    when: "Before restocking",
    title: "Get a clear action plan for tomorrow",
    desc: "See your exact safe restocking budget, overdue customers to remind, supplier bills due this week, and which wholesaler gives the best price.",
  },
];

export default function HomePage() {
  const { demoSignIn } = useApp();
  const router = useRouter();
  const [openingDemo, setOpeningDemo] = useState(false);
  const [snapshot, setSnapshot] = useState(null);
  const [loadingSnapshot, setLoadingSnapshot] = useState(true);

  useEffect(() => {
    let alive = true;
    apiRequest("/public/demo-snapshot")
      .then((data) => {
        if (alive) setSnapshot(data);
      })
      .catch(() => {
        if (alive) setSnapshot(null);
      })
      .finally(() => {
        if (alive) setLoadingSnapshot(false);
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

  const curr = snapshot?.currency || "KES";

  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <PublicNavbar />

      {/* Hero Section */}
      <section className="border-b border-stone-200/80 bg-white">
        <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 py-14 sm:px-6 lg:grid-cols-12 lg:py-20">
          <div className="lg:col-span-6">
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-forest-soft px-3.5 py-1.5 text-xs font-bold text-forest">
              <span>Built for independent shops &amp; minimarts</span>
            </div>
            <h1 className="mt-5 text-4xl font-extrabold leading-[1.12] tracking-tight text-ink sm:text-5xl">
              Know where every shilling goes. Restock with confidence.
            </h1>
            <p className="mt-5 max-w-xl text-base leading-7 text-stone-600 sm:text-lg">
              DukaPilot helps shop owners understand today&apos;s cash, separate business from household spending, recover customer credit, and see how much money is genuinely safe to spend on new stock.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link href="/register" className="btn-primary px-6 py-3.5 text-base shadow-sm">
                Start Free — Set Up Your Shop
                <ArrowRight className="h-4 w-4" />
              </Link>
              <button
                type="button"
                onClick={handleTryDemo}
                disabled={openingDemo}
                className="btn-secondary px-6 py-3.5 text-base"
              >
                {openingDemo ? "Opening Demo Shop..." : "Explore Live Demo Shop"}
              </button>
            </div>

            <div className="mt-7 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs font-medium text-stone-500">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-forest" /> No till replacement needed
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-forest" /> Works offline on any phone
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-forest" /> English &amp; Kiswahili
              </span>
            </div>
          </div>

          {/* Live Database-Backed Product Preview Card */}
          <div className="lg:col-span-6">
            <div className="rounded-3xl border border-stone-200 bg-paper p-5 shadow-soft sm:p-6">
              {loadingSnapshot ? (
                <div className="space-y-4 animate-pulse">
                  <div className="flex items-center justify-between border-b border-stone-200 pb-4">
                    <div className="space-y-2">
                      <div className="h-3 w-28 rounded bg-stone-200" />
                      <div className="h-5 w-52 rounded bg-stone-200" />
                    </div>
                    <div className="h-6 w-28 rounded-full bg-stone-200" />
                  </div>
                  <div className="h-28 rounded-2xl bg-forest/20" />
                  <div className="grid grid-cols-2 gap-3">
                    <div className="h-24 rounded-2xl bg-white border border-stone-200" />
                    <div className="h-24 rounded-2xl bg-white border border-stone-200" />
                    <div className="h-24 rounded-2xl bg-white border border-stone-200" />
                    <div className="h-24 rounded-2xl bg-white border border-stone-200" />
                  </div>
                  <div className="h-12 rounded-2xl bg-amber-100/60" />
                </div>
              ) : snapshot ? (
                <>
                  <div className="flex items-center justify-between border-b border-stone-200 pb-4">
                    <div>
                      <div className="text-xs font-bold uppercase tracking-wider text-forest">
                        Live Demo Shop Summary
                      </div>
                      <div className="text-base font-bold text-ink">
                        {snapshot.business_name} · {snapshot.location}
                      </div>
                    </div>
                    <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800">
                      Live Ledger Data
                    </span>
                  </div>

                  {/* Hero Working Capital Card inside preview */}
                  <div className="mt-4 rounded-2xl bg-forest p-5 text-white">
                    <div className="text-xs font-semibold uppercase tracking-wide text-emerald-100">
                      Safe to Spend on Next Stock Order
                    </div>
                    <div className="mt-1.5 text-3xl font-extrabold tabular-nums">
                      {formatMoney(snapshot.safe_to_spend_on_stock_minor, curr)}
                    </div>
                    <p className="mt-2 text-xs leading-relaxed text-emerald-100/90">
                      Cash &amp; M-Pesa ({formatMoney(snapshot.available_cash_minor, curr)}) + eligible credit &minus;{" "}
                      {formatMoney(snapshot.immediate_obligations_minor, curr)} bills due soon &minus;{" "}
                      {formatMoney(snapshot.protected_reserves_minor, curr)} safety reserve.
                    </p>
                  </div>

                  <div className="mt-4 grid grid-cols-2 gap-3">
                    <div className="rounded-2xl border border-stone-200 bg-white p-4">
                      <div className="text-xs font-medium text-stone-500">Money Received Today</div>
                      <div className="mt-1 text-xl font-bold text-ink tabular-nums">
                        {formatMoney(snapshot.today_received_minor, curr)}
                      </div>
                      <div className="mt-1 text-[11px] font-medium text-emerald-700">Cash &amp; M-Pesa combined</div>
                    </div>
                    <div className="rounded-2xl border border-stone-200 bg-white p-4">
                      <div className="text-xs font-medium text-stone-500">Customers Owe You</div>
                      <div className="mt-1 text-xl font-bold text-red-700 tabular-nums">
                        {formatMoney(snapshot.outstanding_receivables_minor, curr)}
                      </div>
                      <div className="mt-1 text-[11px] font-medium text-red-600">
                        {formatMoney(snapshot.overdue_receivables_minor, curr)} overdue
                      </div>
                    </div>
                    <div className="rounded-2xl border border-stone-200 bg-white p-4">
                      <div className="text-xs font-medium text-stone-500">Shop Profit (30 days)</div>
                      <div className={`mt-1 text-xl font-bold tabular-nums ${snapshot.net_operating_result_minor >= 0 ? "text-ink" : "text-red-700"}`}>
                        {formatMoney(snapshot.net_operating_result_minor, curr)}
                      </div>
                      <div className="mt-1 text-[11px] text-stone-500">After stock cost &amp; expenses</div>
                    </div>
                    <div className="rounded-2xl border border-stone-200 bg-white p-4">
                      <div className="text-xs font-medium text-stone-500">Personal Withdrawals</div>
                      <div className="mt-1 text-xl font-bold text-amber-800 tabular-nums">
                        {formatMoney(snapshot.personal_withdrawals_minor, curr)}
                      </div>
                      <div className="mt-1 text-[11px] text-stone-500">Tracked separately from profit</div>
                    </div>
                  </div>

                  <div className="mt-4 flex items-center justify-between rounded-2xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-xs text-amber-950">
                    <div>
                      <span className="font-bold">Next Action:</span> {snapshot.top_action}
                    </div>
                  </div>
                </>
              ) : (
                <div className="py-10 text-center space-y-3">
                  <div className="text-sm font-bold text-ink">Explore DukaPilot Live</div>
                  <p className="text-xs text-stone-600">
                    Step inside the live interactive shop workspace to see real balances, safe restocking budgets, and daily reports.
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

      {/* The 4 Real Problems Solved */}
      <section className="mx-auto max-w-6xl px-5 py-16 sm:px-6">
        <div className="max-w-2xl">
          <div className="text-xs font-bold uppercase tracking-widest text-forest">Why shop owners switch to DukaPilot</div>
          <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-ink">
            Recording sales isn&apos;t enough. Knowing what to do with your money is what keeps a shop growing.
          </h2>
          <p className="mt-3 text-base text-stone-600">
            Most shopkeepers work hard all day and still wonder at month-end where the profit went. DukaPilot solves the four connected money leaks that hurt independent retailers.
          </p>
        </div>

        <div className="mt-10 grid gap-5 sm:grid-cols-2">
          {PILLARS.map((p) => {
            const Icon = p.icon;
            return (
              <div key={p.title} className="card p-6">
                <div className="inline-flex rounded-2xl bg-forest-soft p-3 text-forest">
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="mt-4 text-lg font-bold text-ink">{p.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-stone-600">{p.desc}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* How It Fits Into Your Day */}
      <section className="border-y border-stone-200 bg-white">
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
              <div key={r.step} className="rounded-2xl border border-stone-200 bg-paper p-6">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-forest">{r.when}</span>
                  <span className="text-sm font-extrabold text-stone-400">{r.step}</span>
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
        <div className="grid gap-6 rounded-3xl bg-forest p-8 text-white sm:p-12 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-8">
            <h2 className="text-2xl font-extrabold tracking-tight sm:text-3xl">
              &ldquo;Before DukaPilot, I knew how much cash was in the drawer — now I know what I actually earned, who owes me, and what I can safely restock tomorrow.&rdquo;
            </h2>
            <p className="mt-3 text-sm text-emerald-100/90">
              Start on the Free plan today or step directly into our interactive Nairobi minimart demo to explore every report, cash count check, and advisor insight.
            </p>
          </div>
          <div className="flex flex-col gap-3 lg:col-span-4">
            <button
              type="button"
              onClick={handleTryDemo}
              disabled={openingDemo}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-white px-5 py-3.5 text-sm font-bold text-forest transition hover:bg-emerald-50"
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
        <div className="mt-12 grid gap-4 sm:grid-cols-3">
          <div className="card flex items-start gap-3 p-5">
            <Smartphone className="mt-0.5 h-5 w-5 shrink-0 text-forest" />
            <div>
              <div className="text-sm font-bold text-ink">Offline-Ready Phone App</div>
              <p className="mt-1 text-xs text-stone-600">Record sales even when network drops. Entries sync automatically when signal returns.</p>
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
