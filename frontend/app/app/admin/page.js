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

      {/* Organizations & Subscriptions */}
      <div className="card p-6">
        <h2 className="text-base font-bold text-ink">Organizations &amp; Subscriptions</h2>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-stone-200 text-xs uppercase text-stone-500">
              <tr>
                <th className="pb-2">Shop Name</th>
                <th className="pb-2">Location</th>
                <th className="pb-2">Plan</th>
                <th className="pb-2">Members</th>
                <th className="pb-2">Type</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {data.organizations.map((org) => (
                <tr key={org.id}>
                  <td className="py-2.5 font-bold text-ink">{org.name}</td>
                  <td className="py-2.5 text-stone-600">{org.location}</td>
                  <td className="py-2.5 capitalize font-semibold text-forest">{org.plan_code}</td>
                  <td className="py-2.5">{org.members_count}</td>
                  <td className="py-2.5"><StatusBadge status={org.is_demo ? "draft" : "confirmed"} label={org.is_demo ? "Demo Shop" : "Live Shop"} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Integration Health + Users */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-6">
          <h2 className="text-base font-bold text-ink">User Management</h2>
          <div className="mt-4 space-y-2.5">
            {data.users.map((u) => (
              <div key={u.id} className="flex items-center justify-between rounded-xl border border-stone-200 bg-paper px-4 py-2.5 text-xs">
                <div>
                  <div className="font-bold text-ink">{u.full_name} {u.is_platform_admin ? "(Admin)" : ""}</div>
                  <div className="text-stone-500">{u.email} · MFA: {u.mfa_enabled ? "On" : "Off"}</div>
                </div>
                {u.id !== user?.id && (
                  <button type="button" onClick={() => toggleUser(u.id)} className="btn-secondary py-1 text-xs">
                    {u.is_active ? "Suspend" : "Reactivate"}
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="card p-6">
          <h2 className="text-base font-bold text-ink">Integration &amp; Security Telemetry</h2>
          <div className="mt-4 space-y-2 text-xs">
            <div className="flex justify-between rounded-xl bg-paper px-3.5 py-2.5">
              <span className="text-stone-500">M-Pesa Daraja Adapter</span>
              <span className="font-bold text-ink">{data.integrations.mpesa.mode}</span>
            </div>
            <div className="flex justify-between rounded-xl bg-paper px-3.5 py-2.5">
              <span className="text-stone-500">Advisor Provider Mode</span>
              <span className="font-bold text-ink">{data.ai_monitoring.provider_mode}</span>
            </div>
            <div className="flex justify-between rounded-xl bg-paper px-3.5 py-2.5">
              <span className="text-stone-500">Pending Outbox Jobs / Failed Syncs</span>
              <span className="font-bold text-ink">{data.summary.pending_outbox_events} / {data.summary.failed_sync_operations}</span>
            </div>
          </div>

          <h3 className="mt-5 text-xs font-bold uppercase tracking-wider text-stone-500">Recent Security Events</h3>
          <div className="mt-2 space-y-1.5 max-h-48 overflow-y-auto text-xs">
            {data.security_events.slice(0, 10).map((e) => (
              <div key={e.id} className="flex items-center justify-between border-b border-stone-100 py-1.5">
                <span className="font-mono font-semibold text-ink">{e.event_type}</span>
                <span className="text-stone-500 truncate max-w-[200px]">{e.detail}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
