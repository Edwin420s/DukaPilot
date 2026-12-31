import Link from "next/link";
import PublicNavbar from "@/components/layout/PublicNavbar";
import PublicFooter from "@/components/layout/PublicFooter";

export default function AboutPage() {
  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <PublicNavbar />
      <main className="mx-auto max-w-4xl flex-1 px-5 py-14 sm:px-6">
        <p className="text-xs font-bold uppercase tracking-widest text-forest">About DukaPilot</p>
        <h1 className="mt-2 text-4xl font-extrabold tracking-tight text-ink">
          Built to protect the working capital of independent retailers.
        </h1>

        <div className="mt-8 space-y-6 text-base leading-8 text-stone-700">
          <p>
            Across Kenya and East Africa, neighbourhood dukas, minimarts, pharmacies, and hardware shops keep communities supplied every single day. Yet even busy, profitable shops struggle with one recurring challenge: <strong>money moves fast, business cash gets mixed with household needs, customer debts go untracked, and restocking becomes guesswork.</strong>
          </p>
          <p>
            DukaPilot was created around a clear principle: small business owners don&apos;t need another complicated cash register or accounting textbook. They need a calm, reliable daily financial control companion that answers four everyday questions honestly:
          </p>
          <div className="card grid gap-4 p-6 sm:grid-cols-2">
            <div className="text-sm font-semibold text-ink">1. How much money came in and went out today?</div>
            <div className="text-sm font-semibold text-ink">2. How much did my shop actually earn after costs?</div>
            <div className="text-sm font-semibold text-ink">3. Who owes me money, and which bills are due soon?</div>
            <div className="text-sm font-semibold text-ink">4. How much is genuinely safe to spend on new stock?</div>
          </div>
          <p>
            We start in Kenya — supporting cash, M-Pesa, and local retail routines in both English and Kiswahili — while building a clean multi-currency financial foundation that serves independent businesses anywhere in the world.
          </p>
        </div>

        <div className="mt-10 flex gap-3">
          <Link href="/register" className="btn-primary">Start Free</Link>
          <Link href="/contact" className="btn-secondary">Talk to Our Team</Link>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
