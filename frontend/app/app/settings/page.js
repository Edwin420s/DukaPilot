"use client";

import { useEffect, useState } from "react";
import { CalendarClock, Download, KeyRound, Lock, Plus, ShieldCheck, Trash2, User } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import StatusBadge from "@/components/ui/StatusBadge";

export default function SettingsPage() {
  const { user, activeBusiness, activeBusinessId, lang, setLang, loadSession, refreshTick, triggerRefresh, showToast } = useApp();
  const [bizForm, setBizForm] = useState({ name: "", business_type: "", location: "", phone: "", allow_negative_stock: false });
  const [profileForm, setProfileForm] = useState({ full_name: "", phone: "" });
  const [periods, setPeriods] = useState([]);
  const [newPeriodOpen, setNewPeriodOpen] = useState(false);
  const [periodForm, setPeriodForm] = useState({ name: "", start_date: "", end_date: "" });
  const [sessions, setSessions] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);

  // MFA Setup State
  const [mfaSetupData, setMfaSetupData] = useState(null);
  const [mfaCode, setMfaCode] = useState("");

  useEffect(() => {
    if (user) {
      setProfileForm({ full_name: user.full_name || "", phone: user.phone || "" });
    }
  }, [user]);

  useEffect(() => {
    if (activeBusiness) {
      setBizForm({
        name: activeBusiness.name || "",
        business_type: activeBusiness.business_type || "",
        location: activeBusiness.location || "",
        phone: activeBusiness.phone || "",
        allow_negative_stock: !!activeBusiness.allow_negative_stock,
      });
    }
  }, [activeBusiness]);

  useEffect(() => {
    if (!activeBusinessId) return;
    Promise.all([
      apiRequest(`/businesses/${activeBusinessId}/periods`).catch(() => []),
      apiRequest("/auth/sessions").catch(() => []),
      apiRequest(`/businesses/${activeBusinessId}/audit-logs`).catch(() => []),
    ]).then(([p, s, a]) => {
      setPeriods(p);
      setSessions(s);
      setAuditLogs(a);
    });
  }, [activeBusinessId, refreshTick]);

  const canManage = ["owner", "manager"].includes(activeBusiness?.role);

  async function saveBusiness(e) {
    e.preventDefault();
    try {
      await apiRequest(`/businesses/${activeBusinessId}`, { method: "PATCH", body: bizForm });
      await loadSession();
      showToast("Shop profile saved.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function saveProfile(e) {
    e.preventDefault();
    try {
      await apiRequest("/auth/me", { method: "PATCH", body: profileForm });
      await loadSession();
      showToast("Your account profile has been updated.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleCreatePeriod(e) {
    e.preventDefault();
    try {
      await apiRequest(`/businesses/${activeBusinessId}/periods`, {
        method: "POST",
        body: periodForm,
      });
      setPeriodForm({ name: "", start_date: "", end_date: "" });
      setNewPeriodOpen(false);
      triggerRefresh();
      showToast("Accounting period created.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function togglePeriod(p) {
    const action = p.status === "open" ? "close" : "reopen";
    try {
      await apiRequest(`/businesses/${activeBusinessId}/periods/${p.id}/${action}`, { method: "POST" });
      triggerRefresh();
      showToast(`Accounting period ${p.name} is now ${action === "close" ? "closed" : "open"}.`);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function startMfa() {
    try {
      const res = await apiRequest("/auth/mfa/setup", { method: "POST" });
      setMfaSetupData(res);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function confirmMfa(e) {
    e.preventDefault();
    try {
      await apiRequest("/auth/mfa/enable", { method: "POST", body: { code: mfaCode } });
      setMfaSetupData(null);
      setMfaCode("");
      await loadSession();
      showToast("Two-Factor Authentication enabled!");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function disableMfa(e) {
    e.preventDefault();
    try {
      await apiRequest("/auth/mfa/disable", { method: "POST", body: { code: mfaCode } });
      setMfaCode("");
      await loadSession();
      showToast("Two-Factor Authentication disabled.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function revokeSession(id) {
    await apiRequest(`/auth/sessions/${id}`, { method: "DELETE" });
    setSessions((prev) => prev.map((s) => (s.id === id ? { ...s, is_revoked: true } : s)));
    showToast("Session revoked.");
  }

  async function handleExportAllData() {
    try {
      const data = await apiRequest(`/businesses/${activeBusinessId}/export-all`);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `dukapilot_full_export_${activeBusiness.name.toLowerCase().replace(/\s+/g, "_")}.json`;
      a.click();
      URL.revokeObjectURL(url);
      showToast("Full business data archive downloaded.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-ink">Settings, Security &amp; Audit Trail</h1>
        <p className="text-sm text-stone-500">Manage your shop profile, language, accounting periods, two-factor security, and audit history.</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
