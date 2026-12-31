"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Menu, X } from "lucide-react";
import { useApp } from "@/lib/authContext";

const LINKS = [
  { href: "/features", label: "Features" },
  { href: "/how-it-works", label: "How It Works" },
  { href: "/pricing", label: "Pricing" },
  { href: "/security", label: "Security" },
  { href: "/about", label: "About" },
  { href: "/contact", label: "Contact" },
];

export default function PublicNavbar() {
  const { user, demoSignIn } = useApp();
  const router = useRouter();
  const [menuOpen, setMenuOpen] = useState(false);
  const [loadingDemo, setLoadingDemo] = useState(false);

  async function handleDemo() {
    setLoadingDemo(true);
    try {
      await demoSignIn("owner");
      router.push("/app");
    } finally {
      setLoadingDemo(false);
    }
  }

  return (
    <header className="sticky top-0 z-40 border-b border-stone-200/90 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3.5 sm:px-6">
        <Link href="/" className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-forest text-base font-extrabold text-white shadow-sm">
            D
          </span>
          <div>
            <div className="text-lg font-extrabold tracking-tight text-ink leading-none">DukaPilot</div>
            <div className="text-[11px] font-medium text-stone-500">Daily Money Control</div>
          </div>
        </Link>

        <nav className="hidden items-center gap-6 md:flex">
          {LINKS.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              className="text-sm font-medium text-stone-600 transition hover:text-forest"
            >
              {l.label}
            </Link>
          ))}
        </nav>

        <div className="hidden items-center gap-2.5 md:flex">
          {user ? (
            <Link href="/app" className="btn-primary">
              Open My Shop
            </Link>
          ) : (
            <>
              <button type="button" onClick={handleDemo} disabled={loadingDemo} className="btn-secondary">
                {loadingDemo ? "Opening Demo..." : "Try Demo Shop"}
              </button>
              <Link href="/login" className="px-3 py-2 text-sm font-semibold text-stone-700 hover:text-forest">
                Sign In
              </Link>
              <Link href="/register" className="btn-primary">
                Start Free
              </Link>
            </>
          )}
        </div>

        <button
          type="button"
          onClick={() => setMenuOpen((v) => !v)}
          className="rounded-xl p-2 text-stone-700 hover:bg-stone-100 md:hidden"
          aria-label="Menu"
        >
          {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {menuOpen && (
        <div className="border-t border-stone-200 bg-white px-5 py-4 md:hidden">
          <div className="flex flex-col gap-2">
            {LINKS.map((l) => (
              <Link
                key={l.href}
                href={l.href}
                onClick={() => setMenuOpen(false)}
                className="rounded-xl px-3 py-2.5 text-sm font-medium text-stone-700 hover:bg-stone-100"
              >
                {l.label}
              </Link>
            ))}
            <div className="mt-3 flex flex-col gap-2 border-t border-stone-200 pt-3">
              {user ? (
                <Link href="/app" onClick={() => setMenuOpen(false)} className="btn-primary w-full">
                  Open My Shop
                </Link>
              ) : (
                <>
                  <button type="button" onClick={handleDemo} disabled={loadingDemo} className="btn-secondary w-full">
                    {loadingDemo ? "Opening Demo..." : "Try Live Demo Shop"}
                  </button>
                  <Link href="/login" onClick={() => setMenuOpen(false)} className="btn-secondary w-full">
                    Sign In
                  </Link>
                  <Link href="/register" onClick={() => setMenuOpen(false)} className="btn-primary w-full">
                    Start Free — Set Up Your Shop
                  </Link>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
