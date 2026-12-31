"use client";

import { useEffect, useState } from "react";
import { Bell, Check, CheckCheck } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import StatusBadge from "@/components/ui/StatusBadge";

export default function NotificationsPage() {
  const { activeBusinessId, refreshTick, showToast } = useApp();
  const [notifData, setNotifData] = useState(null);
  const [prefs, setPrefs] = useState(null);

  useEffect(() => {
    if (!activeBusinessId) return;
    let alive = true;
    async function load() {
      const [n, p] = await Promise.all([
        apiRequest(`/businesses/${activeBusinessId}/notifications`),
        apiRequest(`/businesses/${activeBusinessId}/notifications/preferences`),
      ]);
      if (!alive) return;
      setNotifData(n);
      setPrefs(p);
    }
    load();
    return () => { alive = false; };
  }, [activeBusinessId, refreshTick]);

  async function markRead(id) {
    await apiRequest(`/businesses/${activeBusinessId}/notifications/${id}/read`, { method: "POST" });
    setNotifData((prev) => ({
      ...prev,
      unread_count: Math.max((prev?.unread_count || 1) - 1, 0),
      items: (prev?.items || []).map((i) => (i.id === id ? { ...i, is_read: true } : i)),
    }));
  }

  async function markAllRead() {
    await apiRequest(`/businesses/${activeBusinessId}/notifications/read-all`, { method: "POST" });
    setNotifData((prev) => ({
      ...prev,
      unread_count: 0,
      items: (prev?.items || []).map((i) => ({ ...i, is_read: true })),
    }));
    showToast("All alerts marked as read.");
  }

  async function togglePref(key) {
    const next = { ...prefs, [key]: !prefs[key] };
    setPrefs(next);
    await apiRequest(`/businesses/${activeBusinessId}/notifications/preferences`, {
      method: "PATCH",
      body: { [key]: next[key] },
    });
    showToast("Alert preference saved.");
  }

  const prefRows = [
    ["daily_summary_enabled", "Daily evening business money summary"],
    ["low_stock_alerts", "Low-stock replenishment alerts"],
    ["overdue_debt_alerts", "Overdue customer credit alerts"],
    ["supplier_due_alerts", "Upcoming supplier bill reminders"],
    ["email_enabled", "Send important reminders by Email"],
    ["sms_enabled", "Send urgent alerts by SMS"],
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-ink">Alerts &amp; Reminders</h1>
          <p className="text-sm text-stone-500">
            Actionable alerts only — every notification is designed to help you protect money, stock, or credit.
          </p>
        </div>
        {(notifData?.unread_count || 0) > 0 && (
          <button type="button" onClick={markAllRead} className="btn-secondary">
            <CheckCheck className="h-4 w-4" /> Mark All Read
          </button>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="card p-6 lg:col-span-7">
          <h2 className="text-base font-bold text-ink">
            Recent Alerts ({notifData?.unread_count || 0} unread)
          </h2>
          <div className="mt-4 space-y-3">
            {(notifData?.items || []).length === 0 ? (
              <div className="py-10 text-center text-sm text-stone-500">
                <Bell className="mx-auto mb-2 h-6 w-6 text-stone-300" />
                No notifications yet.
              </div>
            ) : (
              notifData.items.map((n) => (
                <div
                  key={n.id}
                  className={`rounded-2xl border p-4 ${n.is_read ? "border-stone-200 bg-white" : "border-emerald-200 bg-forest-soft/50"}`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="text-sm font-bold text-ink">{n.title}</div>
                    <StatusBadge status={n.severity === "warning" ? "medium" : n.severity === "critical" ? "high" : "confirmed"} label={n.channel} />
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-stone-600">{n.body}</p>
                  <div className="mt-2.5 flex items-center justify-between text-[11px] text-stone-400">
                    <span>{n.created_at.slice(0, 16).replace("T", " ")}</span>
                    {!n.is_read && (
                      <button type="button" onClick={() => markRead(n.id)} className="inline-flex items-center gap-1 font-bold text-forest hover:underline">
                        <Check className="h-3 w-3" /> Mark Read
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="card p-6 lg:col-span-5">
          <h2 className="text-base font-bold text-ink">Alert Preferences</h2>
          <p className="mt-0.5 text-xs text-stone-500">Choose which reminders help you run your shop best.</p>
          {prefs && (
            <div className="mt-4 space-y-3">
              {prefRows.map(([key, label]) => (
                <div key={key} className="flex items-center justify-between rounded-xl border border-stone-200 bg-paper px-4 py-3">
                  <span className="text-xs font-semibold text-ink">{label}</span>
                  <button
                    type="button"
                    onClick={() => togglePref(key)}
                    className={`h-6 w-11 shrink-0 rounded-full p-0.5 transition ${prefs[key] ? "bg-forest" : "bg-stone-300"}`}
                  >
                    <span className={`block h-5 w-5 rounded-full bg-white shadow transition-transform ${prefs[key] ? "translate-x-5" : "translate-x-0"}`} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
