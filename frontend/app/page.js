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

