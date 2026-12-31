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

        {loading ? (
          <div className="mt-12 grid gap-5 md:grid-cols-2 lg:grid-cols-4 animate-pulse">
            {[1, 2, 3, 4].map((n) => (
              <div key={n} className="h-96 rounded-2xl border border-stone-200 bg-white p-6" />
            ))}
          </div>
        ) : error ? (
          <div className="mt-12 rounded-2xl border border-red-200 bg-red-50 p-6 text-center text-sm text-red-800">
            {error}
          </div>
        ) : (
          <div className="mt-12 grid gap-5 md:grid-cols-2 lg:grid-cols-4">
            {plans.map((plan) => {
              const featured = plan.code === "growth";
              const isFree = plan.price_minor_monthly === 0;
              return (
                <div
                  key={plan.code}
                  className={`flex flex-col justify-between rounded-2xl border p-6 shadow-card ${
                    featured
                      ? "border-forest bg-white ring-2 ring-forest/20"
                      : "border-stone-200 bg-white"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <h2 className="text-lg font-bold text-ink">{plan.name}</h2>
                      {featured && (
                        <span className="rounded-full bg-forest-soft px-2.5 py-0.5 text-[11px] font-bold text-forest">
                          Most Popular
                        </span>
                      )}
                    </div>
                    <div className="mt-4 flex items-baseline gap-1">
                      <span className="text-3xl font-extrabold text-ink tabular-nums">
                        {formatMoney(plan.price_minor_monthly, plan.currency)}
                      </span>
                      <span className="text-xs font-medium text-stone-500">
                        / {isFree ? "forever" : "per month"}
                      </span>
                    </div>
                    <p className="mt-3 text-xs leading-relaxed text-stone-600">{plan.tagline}</p>

                    <div className="mt-4 flex flex-wrap gap-1.5 text-[11px] font-semibold text-stone-600">
                      <span className="rounded-md bg-paper px-2 py-0.5 border border-stone-200">
                        Up to {plan.max_members} {plan.max_members === 1 ? "user" : "users"}
                      </span>
                      <span className="rounded-md bg-paper px-2 py-0.5 border border-stone-200">
                        Up to {plan.max_products.toLocaleString()} items
                      </span>
                    </div>

                    <ul className="mt-5 space-y-2.5 text-sm text-stone-700">
                      {(plan.features || []).map((f) => (
                        <li key={f} className="flex items-start gap-2">
                          <Check className="mt-0.5 h-4 w-4 shrink-0 text-forest" />
                          <span className="text-xs leading-relaxed">{f}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <Link
                    href="/register"
                    className={`mt-8 w-full ${featured ? "btn-primary" : "btn-secondary"}`}
                  >
                    {isFree ? "Start Free" : `Choose ${plan.name}`}
                  </Link>
                </div>
              );
            })}
          </div>
        )}
      </main>
      <PublicFooter />
    </div>
  );
}
