"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Check } from "lucide-react";
import PublicNavbar from "@/components/layout/PublicNavbar";
import PublicFooter from "@/components/layout/PublicFooter";
import { apiRequest } from "@/lib/api";
import { formatMoney } from "@/lib/money";

export default function PricingPage() {
  const [plans, setPlans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    apiRequest("/plans")
      .then((res) => {
        if (alive) setPlans(res.plans || []);
      })
      .catch((err) => {
        if (alive) setError(err.message || "Could not load pricing plans right now.");
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, []);

  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <PublicNavbar />
      <main className="mx-auto max-w-6xl flex-1 px-5 py-14 sm:px-6">
        <div className="mx-auto max-w-2xl text-center">
          <p className="text-xs font-bold uppercase tracking-widest text-forest">Transparent Pricing</p>
          <h1 className="mt-2 text-4xl font-extrabold tracking-tight text-ink">
            Honest pricing designed to pay for itself in the first week.
          </h1>
          <p className="mt-4 text-base text-stone-600">
            Start free with zero commitment. Upgrade or downgrade anytime as your shop grows. No hidden transaction fees, no loan commissions.
          </p>
        </div>

