"use client";

const STYLES = {
  confirmed: "bg-emerald-50 text-emerald-800 border-emerald-200",
  active: "bg-emerald-50 text-emerald-800 border-emerald-200",
  paid: "bg-emerald-50 text-emerald-800 border-emerald-200",
  healthy: "bg-emerald-50 text-emerald-800 border-emerald-200",
  completed: "bg-emerald-50 text-emerald-800 border-emerald-200",
  open: "bg-emerald-50 text-emerald-800 border-emerald-200",
  provider_verified: "bg-emerald-50 text-emerald-800 border-emerald-200",
  customer_confirmed: "bg-sky-50 text-sky-800 border-sky-200",
  verification_pending: "bg-sky-50 text-sky-800 border-sky-200",
  manually_recorded: "bg-amber-50 text-amber-800 border-amber-200",
  pending_sync: "bg-amber-50 text-amber-800 border-amber-200",
  pending_payment: "bg-amber-50 text-amber-800 border-amber-200",
  awaiting_payment: "bg-amber-50 text-amber-800 border-amber-200",
  partial: "bg-amber-50 text-amber-800 border-amber-200",
  low_stock: "bg-amber-50 text-amber-800 border-amber-200",
  slow_moving: "bg-stone-100 text-stone-700 border-stone-300",
  medium: "bg-amber-50 text-amber-800 border-amber-200",
  draft: "bg-stone-100 text-stone-700 border-stone-300",
  closed: "bg-stone-100 text-stone-700 border-stone-300",
  cancelled: "bg-stone-100 text-stone-600 border-stone-300",
  expired: "bg-stone-100 text-stone-600 border-stone-300",
  reversed: "bg-stone-100 text-stone-600 border-stone-300 line-through",
  overdue: "bg-red-50 text-red-700 border-red-200",
  unpaid: "bg-red-50 text-red-700 border-red-200",
  failed: "bg-red-50 text-red-700 border-red-200",
  mismatch_flagged: "bg-red-50 text-red-700 border-red-200",
  disputed: "bg-red-50 text-red-700 border-red-200",
  conflict: "bg-red-50 text-red-700 border-red-200",
  rejected: "bg-red-50 text-red-700 border-red-200",
  high: "bg-red-50 text-red-700 border-red-200",
  low: "bg-stone-100 text-stone-700 border-stone-200",
};

const LABELS = {
  confirmed: "Confirmed",
  active: "Active",
  paid: "Paid",
  healthy: "Healthy",
  completed: "Completed",
  open: "Open",
  closed: "Closed",
  provider_verified: "M-Pesa Verified",
  customer_confirmed: "Customer Confirmed",
  verification_pending: "Checking M-Pesa",
  manually_recorded: "Manually Recorded",
  mismatch_flagged: "Amount Mismatch",
  pending_sync: "Pending Sync",
  pending_payment: "STK Push Sent",
  awaiting_payment: "Awaiting Payment",
  cancelled: "Cancelled",
  expired: "Expired",
  failed: "Failed",
  partial: "Partially Paid",
  low_stock: "Low Stock",
  slow_moving: "Slow Moving",
  draft: "Draft",
  reversed: "Reversed",
  overdue: "Overdue",
  unpaid: "Unpaid",
  disputed: "Disputed",
  conflict: "Needs Attention",
  rejected: "Rejected",
  high: "High Priority",
  medium: "Medium",
  low: "Low",
};

export default function StatusBadge({ status, label }) {
  const key = String(status || "confirmed").toLowerCase();
  const cls = STYLES[key] || "bg-stone-100 text-stone-700 border-stone-200";
  const text = label || LABELS[key] || key.replace(/_/g, " ");
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${cls}`}>
      {text}
    </span>
  );
}
