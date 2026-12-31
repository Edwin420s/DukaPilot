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

