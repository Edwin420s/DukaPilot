"use client";

import { useEffect, useState } from "react";
import { CalendarClock, Download, KeyRound, Lock, MessageCircle, Plus, ShieldCheck, Trash2, User } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { parseMajorToMinor } from "@/lib/money";
import StatusBadge from "@/components/ui/StatusBadge";

export default function SettingsPage() {
  const {
    user,
    activeBusiness,
    activeBusinessId,
    lang,
    setLang,
    dataSaver,
    setDataSaver,
    largeText,
    setLargeText,
    loadSession,
    refreshTick,
    triggerRefresh,
    showToast,
  } = useApp();
  const [bizForm, setBizForm] = useState({
    name: "",
    business_type: "",
    location: "",
    phone: "",
    kra_pin: "",
    weekly_sales_goal_major: "",
    weekly_profit_goal_major: "",
    benchmark_opt_in: false,
    allow_negative_stock: false,
  });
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
        kra_pin: activeBusiness.kra_pin || "",
        weekly_sales_goal_major: activeBusiness.weekly_sales_goal_minor
          ? String(activeBusiness.weekly_sales_goal_minor / 100)
          : "",
        weekly_profit_goal_major: activeBusiness.weekly_profit_goal_minor
          ? String(activeBusiness.weekly_profit_goal_minor / 100)
          : "",
        benchmark_opt_in: !!activeBusiness.benchmark_opt_in,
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
      await apiRequest(`/businesses/${activeBusinessId}`, {
        method: "PATCH",
        body: {
          name: bizForm.name,
          business_type: bizForm.business_type,
          location: bizForm.location,
          phone: bizForm.phone,
          kra_pin: bizForm.kra_pin.trim().toUpperCase(),
          weekly_sales_goal_minor: parseMajorToMinor(bizForm.weekly_sales_goal_major),
          weekly_profit_goal_minor: parseMajorToMinor(bizForm.weekly_profit_goal_major),
          benchmark_opt_in: bizForm.benchmark_opt_in,
          allow_negative_stock: bizForm.allow_negative_stock,
        },
      });
      await loadSession();
      triggerRefresh();
      showToast("Shop profile, goals & tax settings saved.");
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
        {/* Shop Profile */}
        <div className="card p-6 lg:col-span-6">
          <h2 className="text-base font-bold text-ink">Shop Profile &amp; Stock Policy</h2>
          <form onSubmit={saveBusiness} className="mt-4 space-y-4">
            <div>
              <label className="label-text">Shop Name</label>
              <input type="text" disabled={!canManage} value={bizForm.name} onChange={(e) => setBizForm({ ...bizForm, name: e.target.value })} className="input-field" />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="label-text">Business Type</label>
                <input type="text" disabled={!canManage} value={bizForm.business_type} onChange={(e) => setBizForm({ ...bizForm, business_type: e.target.value })} className="input-field" />
              </div>
              <div>
                <label className="label-text">Location</label>
                <input type="text" disabled={!canManage} value={bizForm.location} onChange={(e) => setBizForm({ ...bizForm, location: e.target.value })} className="input-field" />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="label-text">Shop Phone (WhatsApp / SMS)</label>
                <input type="text" disabled={!canManage} value={bizForm.phone} onChange={(e) => setBizForm({ ...bizForm, phone: e.target.value })} placeholder="+2547..." className="input-field" />
              </div>
              <div>
                <label className="label-text">Kenya KRA PIN (for eTIMS / TOT)</label>
                <input type="text" disabled={!canManage} value={bizForm.kra_pin} onChange={(e) => setBizForm({ ...bizForm, kra_pin: e.target.value.toUpperCase() })} placeholder="e.g. A001234567B" className="input-field font-mono uppercase" />
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="label-text">Weekly Sales Goal ({activeBusiness?.currency || "KES"})</label>
                <input type="number" min="0" step="100" disabled={!canManage} value={bizForm.weekly_sales_goal_major} onChange={(e) => setBizForm({ ...bizForm, weekly_sales_goal_major: e.target.value })} placeholder="e.g. 65000" className="input-field tabular-nums" />
              </div>
              <div>
                <label className="label-text">Weekly Profit Goal ({activeBusiness?.currency || "KES"})</label>
                <input type="number" min="0" step="100" disabled={!canManage} value={bizForm.weekly_profit_goal_major} onChange={(e) => setBizForm({ ...bizForm, weekly_profit_goal_major: e.target.value })} placeholder="e.g. 15000" className="input-field tabular-nums" />
              </div>
            </div>

            <div className="flex items-center justify-between rounded-xl border border-stone-200 bg-paper px-4 py-3">
              <div>
                <div className="text-xs font-bold text-ink">Opt-In Anonymous Peer Benchmarks</div>
                <div className="text-[11px] text-stone-500">Compare your shop margins privately against Kenyan retail medians.</div>
              </div>
              <input
                type="checkbox"
                disabled={!canManage}
                checked={bizForm.benchmark_opt_in}
                onChange={(e) => setBizForm({ ...bizForm, benchmark_opt_in: e.target.checked })}
                className="h-4 w-4 accent-forest"
              />
            </div>

            <div className="flex items-center justify-between rounded-xl border border-stone-200 bg-paper px-4 py-3">
              <div>
                <div className="text-xs font-bold text-ink">Allow Negative Stock</div>
                <div className="text-[11px] text-stone-500">Off by default to prevent accidental overselling.</div>
              </div>
              <input
                type="checkbox"
                disabled={!canManage}
                checked={bizForm.allow_negative_stock}
                onChange={(e) => setBizForm({ ...bizForm, allow_negative_stock: e.target.checked })}
                className="h-4 w-4 accent-forest"
              />
            </div>

            <div className="flex items-center justify-between rounded-xl border border-stone-200 bg-paper px-4 py-3">
              <div>
                <div className="text-xs font-bold text-ink">Display Language</div>
                <div className="text-[11px] text-stone-500">Full English or Kiswahili workspace</div>
              </div>
              <div className="inline-flex rounded-lg border border-stone-200 bg-white p-0.5 text-xs font-bold">
                <button type="button" onClick={() => setLang("en")} className={`rounded-md px-3 py-1 ${lang === "en" ? "bg-forest text-white" : "text-stone-600"}`}>English</button>
                <button type="button" onClick={() => setLang("sw")} className={`rounded-md px-3 py-1 ${lang === "sw" ? "bg-forest text-white" : "text-stone-600"}`}>Kiswahili</button>
              </div>
            </div>

            <div className="grid gap-2.5 sm:grid-cols-2">
              <label className="flex cursor-pointer items-center justify-between rounded-xl border border-stone-200 bg-paper px-4 py-3">
                <div>
                  <div className="text-xs font-bold text-ink">Data-Saver Mode</div>
                  <div className="text-[11px] text-stone-500">Lighter transitions on weak networks</div>
                </div>
                <input type="checkbox" checked={dataSaver} onChange={(e) => setDataSaver(e.target.checked)} className="h-4 w-4 accent-forest" />
              </label>
              <label className="flex cursor-pointer items-center justify-between rounded-xl border border-stone-200 bg-paper px-4 py-3">
                <div>
                  <div className="text-xs font-bold text-ink">Large Text Mode</div>
                  <div className="text-[11px] text-stone-500">Larger counter readability</div>
                </div>
                <input type="checkbox" checked={largeText} onChange={(e) => setLargeText(e.target.checked)} className="h-4 w-4 accent-forest" />
              </label>
            </div>

            {canManage && (
              <button type="submit" className="btn-primary">Save Shop Settings</button>
            )}
          </form>
        </div>

        {/* Two-Factor Authentication, Account Profile & Data Export */}
        <div className="space-y-6 lg:col-span-6">
          <div className="card p-6">
            <div className="flex items-center gap-2">
              <User className="h-4 w-4 text-forest" />
              <h2 className="text-base font-bold text-ink">My Account Profile</h2>
            </div>
            <form onSubmit={saveProfile} className="mt-4 grid gap-3 sm:grid-cols-2">
              <div>
                <label className="label-text">Full Name</label>
                <input
                  required
                  type="text"
                  value={profileForm.full_name}
                  onChange={(e) => setProfileForm({ ...profileForm, full_name: e.target.value })}
                  className="input-field"
                />
              </div>
              <div>
                <label className="label-text">Phone Number</label>
                <input
                  type="text"
                  value={profileForm.phone}
                  onChange={(e) => setProfileForm({ ...profileForm, phone: e.target.value })}
                  placeholder="+254 7..."
                  className="input-field"
                />
              </div>
              <div className="sm:col-span-2 flex items-center justify-between pt-1">
                <span className="text-xs text-stone-500">Signed in as {user?.email}</span>
                <button type="submit" className="btn-secondary text-xs">Update Profile</button>
              </div>
            </form>
          </div>

          <div className="card p-6">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-forest" />
                <h2 className="text-base font-bold text-ink">Two-Factor Authentication (MFA)</h2>
              </div>
              <StatusBadge status={user?.mfa_enabled ? "confirmed" : "draft"} label={user?.mfa_enabled ? "Enabled" : "Optional"} />
            </div>
            <p className="mt-1.5 text-xs text-stone-500">
              Protect your shop login with a 6-digit code from Google Authenticator, Authy, or Microsoft Authenticator.
            </p>

            {user?.mfa_enabled ? (
              <form onSubmit={disableMfa} className="mt-4 flex gap-2">
                <input type="text" required maxLength={6} value={mfaCode} onChange={(e) => setMfaCode(e.target.value)} placeholder="6-digit code to disable" className="input-field" />
                <button type="submit" className="btn-secondary shrink-0 text-red-700">Disable MFA</button>
              </form>
            ) : mfaSetupData ? (
              <form onSubmit={confirmMfa} className="mt-4 space-y-3 rounded-2xl border border-emerald-200 bg-forest-soft p-4">
                <div className="text-xs font-bold text-forest">Add this setup key to your Authenticator App:</div>
                <div className="rounded-lg bg-white px-3 py-2 font-mono text-xs font-bold text-ink break-all">
                  {mfaSetupData.secret}
                </div>
                <div className="flex gap-2">
                  <input type="text" required maxLength={6} value={mfaCode} onChange={(e) => setMfaCode(e.target.value)} placeholder="Enter 6-digit code" className="input-field" />
                  <button type="submit" className="btn-primary shrink-0">Verify &amp; Enable</button>
                </div>
              </form>
            ) : (
              <button type="button" onClick={startMfa} className="btn-secondary mt-4">
                <ShieldCheck className="h-4 w-4" /> Set Up Authenticator App
              </button>
            )}
          </div>

          {/* Data Ownership, Privacy Promise & Kiswahili/English Support */}
          <div className="card p-6 space-y-4">
            <div>
              <div className="flex items-center gap-2">
                <Download className="h-4 w-4 text-forest" />
                <h2 className="text-base font-bold text-ink">Your Data, Privacy Promise &amp; Support</h2>
              </div>
              <p className="mt-1 text-xs leading-relaxed text-stone-600">
                <strong>Plain Privacy Promise (Kenya DPA 2019):</strong> Your shop&apos;s books belong 100% to you.
                We never sell your financial records, never share customer debts with competitors, and isolate every shop
                with fail-closed database row-level security.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {canManage && (
                <button type="button" onClick={handleExportAllData} className="btn-secondary text-xs">
                  <Download className="h-4 w-4" /> Export All Shop Data (JSON)
                </button>
              )}
              <a
                href={`https://wa.me/254700000000?text=${encodeURIComponent(
                  lang === "sw"
                    ? `Habari timu ya DukaPilot, nahitaji msaada wa duka langu (${activeBusiness?.name || ""}).`
                    : `Hello DukaPilot Support, I need help with my shop (${activeBusiness?.name || ""}).`
                )}`}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-secondary text-xs text-forest"
              >
                <MessageCircle className="h-4 w-4" />
                {lang === "sw" ? "Msaada kwa WhatsApp (Kiswahili)" : "WhatsApp Support (EN / SW)"}
              </a>
            </div>
          </div>
        </div>
      </div>

      {/* Accounting Periods & Active Sessions */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-6">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <CalendarClock className="h-4 w-4 text-forest" />
              <h2 className="text-base font-bold text-ink">Accounting Periods</h2>
            </div>
            {canManage && (
              <button
                type="button"
                onClick={() => setNewPeriodOpen((v) => !v)}
                className="inline-flex items-center gap-1 text-xs font-bold text-forest hover:underline"
              >
                <Plus className="h-3.5 w-3.5" /> {newPeriodOpen ? "Cancel" : "Add Period"}
              </button>
            )}
          </div>
          <p className="mt-1 text-xs text-stone-500">Closing a past month prevents accidental backdated changes.</p>

          {newPeriodOpen && (
            <form onSubmit={handleCreatePeriod} className="mt-4 space-y-3 rounded-2xl border border-stone-200 bg-paper p-4">
              <div>
                <label className="label-text">Period Name</label>
                <input
                  required
                  type="text"
                  value={periodForm.name}
                  onChange={(e) => setPeriodForm({ ...periodForm, name: e.target.value })}
                  placeholder="e.g. 2027-01"
                  className="input-field"
                />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="label-text">Start Date</label>
                  <input
                    required
                    type="date"
                    value={periodForm.start_date}
                    onChange={(e) => setPeriodForm({ ...periodForm, start_date: e.target.value })}
                    className="input-field"
                  />
                </div>
                <div>
                  <label className="label-text">End Date</label>
                  <input
                    required
                    type="date"
                    value={periodForm.end_date}
                    onChange={(e) => setPeriodForm({ ...periodForm, end_date: e.target.value })}
                    className="input-field"
                  />
                </div>
              </div>
              <div className="flex justify-end">
                <button type="submit" className="btn-primary text-xs">Create Accounting Period</button>
              </div>
            </form>
          )}

          <div className="mt-4 space-y-2.5">
            {periods.map((p) => (
              <div key={p.id} className="flex items-center justify-between rounded-xl border border-stone-200 bg-paper px-4 py-3 text-sm">
                <div>
                  <div className="font-bold text-ink">{p.name}</div>
                  <div className="text-xs text-stone-500">{p.start_date} → {p.end_date}</div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={p.status} />
                  {canManage && (
                    <button type="button" onClick={() => togglePeriod(p)} className="text-xs font-bold text-forest hover:underline">
                      {p.status === "open" ? "Close" : "Reopen"}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card p-6">
          <div className="flex items-center gap-2">
            <Lock className="h-4 w-4 text-forest" />
            <h2 className="text-base font-bold text-ink">Active Sign-In Sessions</h2>
          </div>
          <div className="mt-4 space-y-2.5">
            {sessions.slice(0, 6).map((s) => (
              <div key={s.id} className="flex items-center justify-between rounded-xl border border-stone-200 bg-paper px-4 py-2.5 text-xs">
                <div>
                  <div className="font-bold text-ink">{s.device_label}</div>
                  <div className="text-stone-500">IP {s.ip_address} · Signed in {s.created_at.slice(0, 10)}</div>
                </div>
                {s.is_revoked ? (
                  <span className="text-stone-400">Signed out</span>
                ) : (
                  <button type="button" onClick={() => revokeSession(s.id)} className="inline-flex items-center gap-1 font-semibold text-red-700 hover:underline">
                    <Trash2 className="h-3.5 w-3.5" /> Revoke
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Append-Only Audit Trail */}
      <div className="card p-6">
        <h2 className="text-base font-bold text-ink">Shop Audit Trail (Append-Only)</h2>
        <p className="text-xs text-stone-500">Permanent record of every financial posting, reversal, cash count, and role change.</p>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-stone-200 uppercase text-stone-500">
              <tr>
                <th className="pb-2">Time (UTC)</th>
                <th className="pb-2">Person</th>
                <th className="pb-2">Action</th>
                <th className="pb-2">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {auditLogs.slice(0, 20).map((a) => (
                <tr key={a.id}>
                  <td className="py-2.5 whitespace-nowrap text-stone-500">{a.created_at.slice(0, 19).replace("T", " ")}</td>
                  <td className="py-2.5 font-semibold text-ink">{a.actor_name}</td>
                  <td className="py-2.5 font-mono text-forest">{a.action}</td>
                  <td className="py-2.5 text-stone-600">{a.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
