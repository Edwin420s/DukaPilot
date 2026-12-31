import Link from "next/link";
import { EyeOff, FileCheck2, KeyRound, Lock, ShieldCheck, UserCheck } from "lucide-react";
import PublicNavbar from "@/components/layout/PublicNavbar";
import PublicFooter from "@/components/layout/PublicFooter";

const CONTROLS = [
  { icon: Lock, title: "Strict Shop Isolation", desc: "Every shop's records are strictly isolated. Staff can only access the exact shop and permissions you grant." },
  { icon: KeyRound, title: "Two-Factor Security & Session Control", desc: "Protect your shop with an optional 6-digit authenticator code, strong password encryption, automatic login lockout protection, and device session sign-out." },
  { icon: FileCheck2, title: "Uneditable Audit Trail", desc: "Recorded financial entries cannot be silently altered or erased. Corrections are recorded transparently as reversals with a mandatory reason and timestamp." },
  { icon: UserCheck, title: "Role-Based Staff Permissions", desc: "Give cashiers permission to record daily sales without letting them delete entries, view owner withdrawals, or alter settings." },
  { icon: EyeOff, title: "Zero Data Selling — Ever", desc: "We never sell your revenue, customer contacts, or supplier prices to lenders, brokers, or advertisers." },
  { icon: ShieldCheck, title: "Aligned with Kenya Data Protection Act, 2019", desc: "Clear privacy notices, data minimization, lawful processing, and one-click export of all your business data whenever you wish." },
];

export default function SecurityPage() {
  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <PublicNavbar />
      <main className="mx-auto max-w-5xl flex-1 px-5 py-14 sm:px-6">
        <p className="text-xs font-bold uppercase tracking-widest text-forest">Security &amp; Privacy</p>
        <h1 className="mt-2 text-4xl font-extrabold tracking-tight text-ink">
          Your shop&apos;s financial numbers are private, protected, and always yours.
        </h1>
        <p className="mt-4 max-w-2xl text-base leading-7 text-stone-600">
          Trust is the foundation of DukaPilot. Every calculation is verifiable, every correction leaves a clear audit record, and your business remains in complete control of its money and data.
        </p>

        <div className="mt-10 grid gap-5 sm:grid-cols-2">
          {CONTROLS.map((c) => {
            const Icon = c.icon;
            return (
              <div key={c.title} className="card p-6">
                <div className="inline-flex rounded-2xl bg-forest-soft p-3 text-forest">
                  <Icon className="h-5 w-5" />
                </div>
                <h2 className="mt-4 text-base font-bold text-ink">{c.title}</h2>
                <p className="mt-2 text-sm leading-relaxed text-stone-600">{c.desc}</p>
              </div>
            );
          })}
        </div>

        <div className="mt-10 flex gap-3">
          <Link href="/legal" className="btn-secondary">Read Full Privacy Policy &amp; Terms</Link>
          <Link href="/contact" className="btn-primary">Ask a Security Question</Link>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
