import Link from "next/link";
import {
  BarChart3,
  BellRing,
  BookOpenCheck,
  Calculator,
  FileDown,
  HandCoins,
  Package,
  ShieldCheck,
  Split,
  Truck,
  Users,
  WifiOff,
} from "lucide-react";
import PublicNavbar from "@/components/layout/PublicNavbar";
import PublicFooter from "@/components/layout/PublicFooter";

const FEATURES = [
  { icon: Calculator, title: "Safe Restocking Budget", desc: "Calculates your real available working capital from cash, M-Pesa, eligible customer credit, supplier bills due soon, and a safety reserve you control." },
  { icon: Split, title: "Shop vs. Personal Separation", desc: "Personal withdrawals are kept completely separate from shop expenses like rent, power, and wages so your real business profit is never distorted." },
  { icon: HandCoins, title: "Customer Credit Book", desc: "Track credit sales, partial repayments, due dates, credit limits, dispute notes, printable statements, and friendly debt reminders." },
  { icon: Truck, title: "Supplier Bills & Price Compare", desc: "Monitor supplier invoices and partial payments, get due-date alerts, and compare wholesale unit prices across your suppliers." },
  { icon: Package, title: "Inventory & Slow-Stock Alerts", desc: "Weighted-average stock valuation, low-stock reorder alerts, damaged/returned stock tracking, and detection of slow-moving goods tying up cash." },
  { icon: BookOpenCheck, title: "1-Minute Daily Cash Count", desc: "Count your cash drawer or M-Pesa till at close, compare against expected balance, and spot missing shillings immediately." },
  { icon: BarChart3, title: "Plain-Language Business Advisor", desc: "Ask questions about your shop in English or Kiswahili and receive prioritized daily action plans grounded strictly in your recorded numbers." },
  { icon: FileDown, title: "11 Verified Financial Statements", desc: "Daily Cash, Profit & Loss, Cash Flow, Balance Sheet, Trial Balance, Customer Debts, Supplier Payables, Inventory Valuation, and Product Margins in PDF, Excel & CSV." },
  { icon: WifiOff, title: "Works Even Without Internet", desc: "Record sales offline with clear Draft and Pending Sync indicators. Entries synchronize safely without duplicate posting once you reconnect." },
  { icon: Users, title: "Staff Roles & Multiple Shops", desc: "Run one or multiple shops under one owner login. Give cashiers, managers, and accountants only the exact access they need." },
  { icon: BellRing, title: "M-Pesa Verification Clarity", desc: "Clearly distinguishes manually typed M-Pesa codes, customer-confirmed payments, and independently verified M-Pesa settlement records." },
  { icon: ShieldCheck, title: "Easy CSV Import & Full Audit Trail", desc: "Bring in existing products, customers, or spreadsheet sales with row-by-row validation. Every correction uses clean reversals with full history." },
];

export default function FeaturesPage() {
  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <PublicNavbar />
      <main className="mx-auto max-w-6xl flex-1 px-5 py-14 sm:px-6">
        <div className="max-w-2xl">
          <p className="text-xs font-bold uppercase tracking-widest text-forest">Product Features</p>
          <h1 className="mt-2 text-4xl font-extrabold tracking-tight text-ink">
            Every tool an independent retailer needs to control business money.
          </h1>
          <p className="mt-4 text-base leading-7 text-stone-600">
            Designed around how real shops operate — simple screens on the surface, rock-solid financial accuracy underneath.
          </p>
        </div>

        <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => {
            const Icon = f.icon;
            return (
              <div key={f.title} className="card p-6">
                <div className="inline-flex rounded-2xl bg-forest-soft p-3 text-forest">
                  <Icon className="h-5 w-5" />
                </div>
                <h2 className="mt-4 text-base font-bold text-ink">{f.title}</h2>
                <p className="mt-2 text-sm leading-relaxed text-stone-600">{f.desc}</p>
              </div>
            );
          })}
        </div>

        <div className="mt-14 card flex flex-wrap items-center justify-between gap-4 p-8">
          <div>
            <h3 className="text-xl font-bold text-ink">Ready to see it working with real shop numbers?</h3>
            <p className="mt-1 text-sm text-stone-600">Start free in under 2 minutes or explore Mama Amina&apos;s Minimart demo.</p>
          </div>
          <div className="flex gap-3">
            <Link href="/pricing" className="btn-secondary">Compare Plans</Link>
            <Link href="/register" className="btn-primary">Start Free</Link>
          </div>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
