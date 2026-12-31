import PublicNavbar from "@/components/layout/PublicNavbar";
import PublicFooter from "@/components/layout/PublicFooter";

export default function LegalPage() {
  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <PublicNavbar />
      <main className="mx-auto max-w-4xl flex-1 px-5 py-14 sm:px-6">
        <p className="text-xs font-bold uppercase tracking-widest text-forest">Terms &amp; Privacy</p>
        <h1 className="mt-2 text-3xl font-extrabold tracking-tight text-ink">
          Terms of Service &amp; Privacy Policy
        </h1>
        <p className="mt-2 text-xs text-stone-500">Aligned with the Kenya Data Protection Act, 2019</p>

        <div className="mt-8 space-y-6">
          <section className="card p-6">
            <h2 className="text-lg font-bold text-ink">1. Data Ownership &amp; Lawful Processing</h2>
            <p className="mt-2 text-sm leading-relaxed text-stone-600">
              All business transactions, customer credit records, supplier invoices, and inventory records entered into DukaPilot belong exclusively to the Business Organization. DukaPilot processes this data strictly to deliver financial reporting, working-capital insights, and reconciliation services requested by you.
            </p>
          </section>

          <section className="card p-6">
            <h2 className="text-lg font-bold text-ink">2. Financial Control &amp; User Responsibility</h2>
            <p className="mt-2 text-sm leading-relaxed text-stone-600">
              DukaPilot is a financial intelligence and control platform — not a bank, payment custodian, lender, or tax filing authority. Every payment, restocking order, or credit decision remains under your direct control. Calculations reflect the records entered and reconciled by your team.
            </p>
          </section>

          <section className="card p-6">
            <h2 className="text-lg font-bold text-ink">3. Your Privacy Rights &amp; Data Export</h2>
            <p className="mt-2 text-sm leading-relaxed text-stone-600">
              Under the Kenya Data Protection Act, 2019, you have the right to access, correct, export, and request deletion of your personal data subject to statutory financial retention rules. Business owners can export their complete data directly from Settings at any time.
            </p>
          </section>

          <section className="card p-6">
            <h2 className="text-lg font-bold text-ink">4. No Selling of Financial Information</h2>
            <p className="mt-2 text-sm leading-relaxed text-stone-600">
              DukaPilot never sells business financial records, customer phone numbers, or wholesale pricing information to third parties, advertisers, or unauthorized lenders.
            </p>
          </section>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
