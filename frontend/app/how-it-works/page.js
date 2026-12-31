import Link from "next/link";
import PublicNavbar from "@/components/layout/PublicNavbar";
import PublicFooter from "@/components/layout/PublicFooter";

const STEPS = [
  {
    n: "Step 1",
    title: "Set up your shop in 2 minutes",
    desc: "Enter your shop name, currency (KES, UGX, TZS, USD, and more), and your starting Cash Box, M-Pesa Till, and Bank balances. Add your top products or import them from Excel/CSV.",
  },
  {
    n: "Step 2",
    title: "Record daily money movements effortlessly",
    desc: "Tap '+ Record' to log cash sales, M-Pesa receipts, credit sales, shop expenses, stock purchases, customer repayments, or personal withdrawals. Even if internet drops, DukaPilot saves your entry safely and syncs when you reconnect.",
  },
  {
    n: "Step 3",
    title: "Close the day with a 1-minute cash check",
    desc: "Count your cash drawer and check your M-Pesa Till balance. Enter the counted figure — DukaPilot compares it with your expected balance and flags any unexplained difference right away.",
  },
  {
    n: "Step 4",
    title: "Know exactly what to do tomorrow",
    desc: "Before visiting the wholesaler, check your Safe to Spend on Stock figure, see which fast-moving items are running low, see which suppliers offer the best price, and remind overdue credit customers.",
  },
];

export default function HowItWorksPage() {
  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <PublicNavbar />
      <main className="mx-auto max-w-4xl flex-1 px-5 py-14 sm:px-6">
        <p className="text-xs font-bold uppercase tracking-widest text-forest">How It Works</p>
        <h1 className="mt-2 text-4xl font-extrabold tracking-tight text-ink">
          A calm daily routine that protects your shop&apos;s money.
        </h1>
        <p className="mt-4 text-base leading-7 text-stone-600">
          You don&apos;t need to throw away your existing till or learn accounting jargon. DukaPilot fits around the way you already run your shop.
        </p>

        <div className="mt-10 space-y-5">
          {STEPS.map((s) => (
            <div key={s.n} className="card flex flex-col gap-3 p-6 sm:flex-row sm:items-start sm:gap-6">
              <div className="inline-flex shrink-0 rounded-xl bg-forest-soft px-3.5 py-2 text-xs font-extrabold uppercase tracking-wide text-forest">
                {s.n}
              </div>
              <div>
                <h2 className="text-lg font-bold text-ink">{s.title}</h2>
                <p className="mt-1.5 text-sm leading-relaxed text-stone-600">{s.desc}</p>
              </div>
            </div>
          ))}
        </div>

        <div className="mt-12 flex flex-wrap gap-3">
          <Link href="/register" className="btn-primary px-6 py-3">Start Free Today</Link>
          <Link href="/pricing" className="btn-secondary px-6 py-3">See Simple Monthly Plans</Link>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
