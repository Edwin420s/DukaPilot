"use client";

import { useEffect, useState } from "react";
import { Check, CreditCard } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney } from "@/lib/money";
import StatusBadge from "@/components/ui/StatusBadge";

export default function BillingPage() {
  const { activeBusiness, activeBusinessId, refreshTick, showToast } = useApp();
  const [billing, setBilling] = useState(null);
  const [changing, setChanging] = useState("");

  useEffect(() => {
    if (!activeBusinessId) return;
    apiRequest(`/businesses/${activeBusinessId}/billing`).then(setBilling).catch(() => {});
  }, [activeBusinessId, refreshTick]);

  const canManage = activeBusiness?.role === "owner";

  async function handlePlanChange(planCode) {
    setChanging(planCode);
    try {
      const updated = await apiRequest(`/businesses/${activeBusinessId}/billing/plan`, {
        method: "POST",
        body: { plan_code: planCode, payment_method: "mpesa" },
      });
      setBilling(updated);
      showToast(`Subscription switched to ${updated.subscription.plan_name} plan.`);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setChanging("");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-ink">Plan &amp; Billing</h1>
        <p className="text-sm text-stone-500">Simple monthly plans priced transparently in KES. Upgrade or downgrade anytime.</p>
      </div>

      {billing && (
        <>
          {/* Current Plan & Usage Meters */}
          <div className="card grid gap-6 p-6 md:grid-cols-3">
            <div>
              <div className="text-xs font-bold uppercase tracking-wider text-stone-500">Current Plan</div>
              <div className="mt-1 flex items-center gap-2">
                <span className="text-2xl font-extrabold text-ink">{billing.subscription.plan_name}</span>
                <StatusBadge status={billing.subscription.status} />
              </div>
              <p className="mt-1 text-xs text-stone-500">
                {formatMoney(billing.subscription.price_minor_monthly, billing.subscription.currency)} / month · Renews{" "}
                {billing.subscription.current_period_end.slice(0, 10)}
              </p>
            </div>

            <div>
              <div className="flex justify-between text-xs font-semibold text-stone-600">
                <span>Team Members Used</span>
                <span>{billing.usage.members_used} / {billing.usage.members_limit}</span>
              </div>
              <div className="mt-2 h-2.5 overflow-hidden rounded-full bg-stone-100">
                <div
                  className="h-full rounded-full bg-forest"
                  style={{ width: `${Math.min(100, (billing.usage.members_used / Math.max(1, billing.usage.members_limit)) * 100)}%` }}
                />
              </div>
            </div>

            <div>
              <div className="flex justify-between text-xs font-semibold text-stone-600">
                <span>Products Tracked</span>
                <span>{billing.usage.products_used} / {billing.usage.products_limit}</span>
              </div>
              <div className="mt-2 h-2.5 overflow-hidden rounded-full bg-stone-100">
                <div
                  className="h-full rounded-full bg-forest"
                  style={{ width: `${Math.min(100, (billing.usage.products_used / Math.max(1, billing.usage.products_limit)) * 100)}%` }}
                />
              </div>
            </div>
          </div>

