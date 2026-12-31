"use client";

import { useEffect, useState } from "react";
import { Activity, Building2, Cpu, ShieldAlert, ShieldCheck, Users } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney } from "@/lib/money";
import MetricCard from "@/components/ui/MetricCard";
import StatusBadge from "@/components/ui/StatusBadge";

export default function PlatformAdminPage() {
  const { user, showToast } = useApp();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiRequest("/admin/overview")
      .then(setData)
      .catch((err) => setError(err.message || "Platform admin access required."));
  }, []);

  async function toggleUser(userId) {
    try {
      const res = await apiRequest(`/admin/users/${userId}/toggle-active`, { method: "PATCH" });
      setData((prev) => ({
        ...prev,
        users: prev.users.map((u) => (u.id === userId ? { ...u, is_active: res.is_active } : u)),
      }));
      showToast("User account status updated.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  if (error) {
    return (
      <div className="card p-8 text-center">
        <ShieldAlert className="mx-auto h-8 w-8 text-red-600" />
        <h1 className="mt-3 text-lg font-bold text-ink">Restricted Area</h1>
        <p className="mt-1 text-sm text-stone-600">{error}</p>
      </div>
    );
  }

  if (!data) return <div className="card p-8 text-center text-sm text-stone-500">Loading platform health...</div>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-ink">Platform Administration</h1>
          <p className="text-xs text-stone-500">{data.privacy_notice}</p>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-forest-soft px-3 py-1 text-xs font-bold text-forest">
          <ShieldCheck className="h-4 w-4" /> System Healthy
        </span>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard title="Active Shops" value={String(data.summary.total_organizations)} subtitle="Isolated tenant organizations" icon={Building2} />
        <MetricCard title="Total Users" value={`${data.summary.active_users} / ${data.summary.total_users}`} subtitle="Active platform accounts" icon={Users} />
        <MetricCard title="Monthly Subscription MRR" value={formatMoney(data.summary.mrr_minor, "KES")} subtitle={`${data.summary.total_transactions_recorded} transactions processed`} icon={Activity} tone="sage" />
        <MetricCard
          title="Advisor Runs & Safety"
          value={String(data.ai_monitoring.total_runs)}
          subtitle={`${data.ai_monitoring.blocked_injection_attempts} blocked prompt-boundary attempts`}
          icon={Cpu}
        />
      </div>

