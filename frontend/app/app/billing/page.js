"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Check, CreditCard, Smartphone, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney } from "@/lib/money";
import StatusBadge from "@/components/ui/StatusBadge";

export default function BillingPage() {
  const { activeBusiness, activeBusinessId, refreshTick, showToast } = useApp();
  const [billing, setBilling] = useState(null);
  const [changing, setChanging] = useState("");
  const [cancelling, setCancelling] = useState(false);
  const [paymentMethod, setPaymentMethod] = useState("mpesa");
  const [payerPhone, setPayerPhone] = useState("");
  const [checkoutBanner, setCheckoutBanner] = useState(null);

  useEffect(() => {
    if (!activeBusinessId) return;
    apiRequest(`/businesses/${activeBusinessId}/billing`).then(setBilling).catch(() => {});
  }, [activeBusinessId, refreshTick]);

  useEffect(() => {
    if (activeBusiness?.phone && !payerPhone) {
      setPayerPhone(activeBusiness.phone);
    }
  }, [activeBusiness]);

  const canManage = activeBusiness?.role === "owner";

  async function handlePlanChange(planCode) {
    setChanging(planCode);
    try {
      const updated = await apiRequest(`/businesses/${activeBusinessId}/billing/plan`, {
        method: "POST",
        body: {
          plan_code: planCode,
          payment_method: paymentMethod,
          payer_phone: payerPhone,
        },
      });
      setBilling(updated);
      if (updated.checkout?.payment_required) {
        setCheckoutBanner(updated.checkout);
        showToast(updated.checkout.instructions || "Upgrade invoice created — awaiting verified payment.");
      } else {
        setCheckoutBanner(null);
        showToast(`Subscription switched to ${updated.subscription.plan_name} plan.`);
      }
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setChanging("");
    }
  }

  async function handleCancelInvoice(invoiceId) {
    setCancelling(true);
    try {
      const updated = await apiRequest(`/businesses/${activeBusinessId}/billing/invoices/${invoiceId}/cancel`, {
        method: "POST",
      });
      setBilling(updated);
      setCheckoutBanner(null);
      showToast("Pending upgrade invoice cancelled. Your active plan was not changed.");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setCancelling(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-ink">Plan &amp; Billing</h1>
        <p className="text-sm text-stone-500">
          Transparent monthly plans in KES. Paid plans activate strictly after verified M-Pesa or invoice payment settlement.
        </p>
      </div>

      {billing && (
        <>
          {/* Current Plan & Usage Meters */}
          <div className="card grid gap-6 p-6 md:grid-cols-3">
            <div>
              <div className="text-xs font-bold uppercase tracking-wider text-stone-500">Current Active Plan</div>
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

          {/* Pending Payment Checkout Banner */}
          {billing.pending_invoice && (
            <div className="rounded-2xl border border-amber-200 bg-amber-50 p-5">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="flex items-start gap-3">
                  <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-amber-800" />
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-bold text-amber-950">
                        Pending Upgrade Invoice: {billing.pending_invoice.invoice_number}
                      </span>
                      <StatusBadge status={billing.pending_invoice.status} />
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-amber-900">
                      {checkoutBanner?.instructions ||
                        `Amount due: ${formatMoney(billing.pending_invoice.amount_minor, billing.pending_invoice.currency)} for the ${billing.pending_invoice.plan_code} plan. Your shop remains on ${billing.subscription.plan_name} until payment is verified.`}
                    </p>
                  </div>
                </div>
                {canManage && (
                  <button
                    type="button"
                    disabled={cancelling}
                    onClick={() => handleCancelInvoice(billing.pending_invoice.id)}
                    className="btn-secondary text-xs text-red-700"
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    {cancelling ? "Cancelling..." : "Cancel Pending Invoice"}
                  </button>
                )}
              </div>
            </div>
          )}

          {/* Checkout Method Selector */}
          {canManage && (
            <div className="card flex flex-wrap items-end gap-4 p-5">
              <div>
                <label className="label-text">Checkout Method for Paid Upgrades</label>
                <select
                  value={paymentMethod}
                  onChange={(e) => setPaymentMethod(e.target.value)}
                  className="input-field w-48"
                >
                  <option value="mpesa">M-Pesa (STK Push / Paybill)</option>
                  <option value="invoice">Bank Transfer / Invoice</option>
                  <option value="card">Card</option>
                </select>
              </div>
              {paymentMethod === "mpesa" && (
                <div>
                  <label className="label-text">M-Pesa Phone Number</label>
                  <div className="relative">
                    <Smartphone className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-stone-400" />
                    <input
                      type="text"
                      value={payerPhone}
                      onChange={(e) => setPayerPhone(e.target.value)}
                      placeholder="+254712345678"
                      className="input-field w-56 pl-9"
                    />
                  </div>
                </div>
              )}
              <div className="text-xs text-stone-500">
                {billing.payment_provider?.mpesa_stk_configured
                  ? `Live M-Pesa STK Push enabled (Shortcode ${billing.payment_provider.shortcode}).`
                  : "Live M-Pesa STK Push is not connected on this server — selecting a paid plan issues a verifiable pending invoice."}
              </div>
            </div>
          )}

          {/* Available Plans */}
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
            {billing.available_plans.map((p) => {
              const isCurrent = billing.subscription.plan_code === p.code;
              const isPendingTarget = billing.pending_invoice?.plan_code === p.code;
              return (
                <div
                  key={p.code}
                  className={`flex flex-col justify-between rounded-2xl border p-5 shadow-card ${
                    isCurrent ? "border-forest bg-forest-soft/40 ring-2 ring-forest/20" : "border-stone-200 bg-white"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <h2 className="text-base font-bold text-ink">{p.name}</h2>
                      {isCurrent && <span className="rounded-full bg-forest px-2.5 py-0.5 text-[10px] font-bold text-white">Active</span>}
                      {!isCurrent && isPendingTarget && <StatusBadge status={billing.pending_invoice.status} />}
                    </div>
                    <div className="mt-3 text-2xl font-extrabold text-ink tabular-nums">
                      {formatMoney(p.price_minor_monthly, p.currency)}
                      <span className="text-xs font-normal text-stone-500"> / mo</span>
                    </div>
                    <p className="mt-2 text-xs text-stone-600">{p.tagline}</p>
                    <ul className="mt-4 space-y-2 text-xs text-stone-700">
                      {p.features.map((f) => (
                        <li key={f} className="flex items-start gap-1.5">
                          <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-forest" />
                          <span>{f}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <button
                    type="button"
                    disabled={isCurrent || !canManage || !!changing}
                    onClick={() => handlePlanChange(p.code)}
                    className={`mt-6 w-full ${isCurrent ? "btn-secondary" : "btn-primary"}`}
                  >
                    {isCurrent
                      ? "Current Plan"
                      : changing === p.code
                      ? "Starting Checkout..."
                      : p.price_minor_monthly === 0
                      ? "Switch to Free"
                      : `Checkout ${p.name}`}
                  </button>
                </div>
              );
            })}
          </div>

          {/* Billing Invoices */}
          <div className="card p-6">
            <div className="flex items-center gap-2">
              <CreditCard className="h-4 w-4 text-forest" />
              <h2 className="text-base font-bold text-ink">Billing History</h2>
            </div>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-stone-200 text-xs uppercase text-stone-500">
                  <tr>
                    <th className="pb-2">Invoice #</th>
                    <th className="pb-2">Plan</th>
                    <th className="pb-2">Issued</th>
                    <th className="pb-2">Payment Ref</th>
                    <th className="pb-2 text-right">Amount</th>
                    <th className="pb-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {billing.invoices.length === 0 ? (
                    <tr><td colSpan={6} className="py-6 text-center text-stone-500">No invoices issued yet.</td></tr>
                  ) : (
                    billing.invoices.map((inv) => (
                      <tr key={inv.id}>
                        <td className="py-2.5 font-mono text-xs font-bold">{inv.invoice_number}</td>
                        <td className="py-2.5 capitalize">{inv.plan_code}</td>
                        <td className="py-2.5 text-xs text-stone-500">{inv.issued_at.slice(0, 10)}</td>
                        <td className="py-2.5 font-mono text-xs text-stone-600">{inv.payment_reference || "-"}</td>
                        <td className="py-2.5 text-right font-bold tabular-nums">{formatMoney(inv.amount_minor, inv.currency)}</td>
                        <td className="py-2.5"><StatusBadge status={inv.status} /></td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
