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

