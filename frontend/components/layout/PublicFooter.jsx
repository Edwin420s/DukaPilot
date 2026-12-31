import Link from "next/link";

export default function PublicFooter() {
  return (
    <footer className="border-t border-stone-200 bg-white">
      <div className="mx-auto max-w-6xl px-5 py-12 sm:px-6">
        <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-forest text-sm font-extrabold text-white">
                D
              </span>
              <span className="text-lg font-extrabold text-ink">DukaPilot</span>
            </div>
            <p className="mt-3 text-sm leading-relaxed text-stone-600">
              Financial clarity and working-capital control for independent shop owners, minimarts, and growing retailers.
            </p>
            <p className="mt-3 text-xs text-stone-500">Nairobi, Kenya · Built for East Africa & beyond</p>
          </div>

          <div>
            <h4 className="text-xs font-bold uppercase tracking-wider text-stone-500">Product</h4>
            <ul className="mt-3 space-y-2 text-sm text-stone-600">
              <li><Link href="/features" className="hover:text-forest">Features</Link></li>
              <li><Link href="/how-it-works" className="hover:text-forest">How It Works</Link></li>
              <li><Link href="/pricing" className="hover:text-forest">Pricing in KES</Link></li>
              <li><Link href="/register" className="hover:text-forest">Create Free Account</Link></li>
            </ul>
          </div>

          <div>
            <h4 className="text-xs font-bold uppercase tracking-wider text-stone-500">Trust & Support</h4>
            <ul className="mt-3 space-y-2 text-sm text-stone-600">
              <li><Link href="/security" className="hover:text-forest">Security & Data Protection</Link></li>
              <li><Link href="/about" className="hover:text-forest">Our Mission</Link></li>
              <li><Link href="/contact" className="hover:text-forest">Contact Support</Link></li>
              <li><Link href="/legal" className="hover:text-forest">Terms & Privacy Policy</Link></li>
            </ul>
          </div>

          <div>
            <h4 className="text-xs font-bold uppercase tracking-wider text-stone-500">Our Promise</h4>
            <p className="mt-3 text-sm leading-relaxed text-stone-600">
              Your business data belongs strictly to you. We never sell your financial records, never push predatory loans, and never mix personal spending with shop profit.
            </p>
          </div>
        </div>

        <div className="mt-10 flex flex-wrap items-center justify-between gap-4 border-t border-stone-200 pt-6 text-xs text-stone-500">
          <span>&copy; {new Date().getFullYear()} DukaPilot. All rights reserved.</span>
          <span>Designed with the Kenya Data Protection Act, 2019 in mind.</span>
        </div>
      </div>
    </footer>
  );
}
