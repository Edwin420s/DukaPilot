"use client";

import { useEffect, useState } from "react";
import { ArrowLeftRight, CheckCircle2, ClipboardCheck, FileSpreadsheet, MessageSquareText, Plus, ShieldCheck, Smartphone, Upload, Wallet } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney, parseMajorToMinor } from "@/lib/money";
import StatusBadge from "@/components/ui/StatusBadge";
import Modal from "@/components/ui/Modal";

export default function MoneyPage() {
  const { activeBusiness, activeBusinessId, openQuickRecord, loadSession, refreshTick, triggerRefresh, showToast } = useApp();
  const [accounts, setAccounts] = useState([]);
  const [recons, setRecons] = useState([]);
  const [mpesaTxs, setMpesaTxs] = useState([]);
  const [mpesaStatus, setMpesaStatus] = useState(null);
  const [loading, setLoading] = useState(true);

  // Add account modal
  const [addOpen, setAddOpen] = useState(false);
  const [accForm, setAccForm] = useState({ name: "", account_type: "mobile_money", provider_name: "", account_ref: "", opening_balance: "" });

  // Set opening balances modal
  const [openingOpen, setOpeningOpen] = useState(false);
  const [openingMap, setOpeningMap] = useState({});
  const [savingOpening, setSavingOpening] = useState(false);

  // Daily Cash Count Reconciliation form
  const [reconOpen, setReconOpen] = useState(false);
  const [reconForm, setReconForm] = useState({ account_id: "", counted_balance: "", notes: "", post_adjustment: false });
  const [activeRecon, setActiveRecon] = useState(null);

  // Record M-Pesa Reference modal
  const [mpesaModal, setMpesaModal] = useState(false);
  const [mpesaForm, setMpesaForm] = useState({ mpesa_receipt: "", phone_number: "", payer_name: "", amount: "", verification_status: "customer_confirmed" });
  const [verifyingId, setVerifyingId] = useState("");

  // Paste M-Pesa SMS → Instant Record
  const [smsText, setSmsText] = useState("");
  const [smsParsed, setSmsParsed] = useState(null);
  const [smsBusy, setSmsBusy] = useState(false);

  // 2-Minute M-Pesa Statement CSV Importer
  const [stmtCsv, setStmtCsv] = useState("");
  const [stmtPreview, setStmtPreview] = useState(null);
  const [stmtBusy, setStmtBusy] = useState(false);

  useEffect(() => {
    if (!activeBusinessId) return;
    let alive = true;
    async function load() {
      setLoading(true);
      try {
        const [a, r, m, ms] = await Promise.all([
          apiRequest(`/businesses/${activeBusinessId}/accounts?payment_only=true`),
          apiRequest(`/businesses/${activeBusinessId}/reconciliations`),
          apiRequest(`/businesses/${activeBusinessId}/mpesa/transactions`),
          apiRequest(`/businesses/${activeBusinessId}/mpesa/status`),
        ]);
        if (!alive) return;
        setAccounts(a);
        setRecons(r);
        setMpesaTxs(m);
        setMpesaStatus(ms);
        if (a[0] && !reconForm.account_id) setReconForm((f) => ({ ...f, account_id: a[0].id }));
      } finally {
        if (alive) setLoading(false);
      }
    }
    load();
    return () => { alive = false; };
  }, [activeBusinessId, refreshTick]);

  const curr = activeBusiness?.currency || "KES";
  const totalCash = accounts.reduce((sum, a) => sum + (a.balance_minor || 0), 0);

  async function handleAddAccount(e) {
    e.preventDefault();
    try {
      await apiRequest(`/businesses/${activeBusinessId}/accounts`, {
        method: "POST",
        body: {
          name: accForm.name,
          account_type: accForm.account_type,
          provider_name: accForm.provider_name,
          account_ref: accForm.account_ref,
          opening_balance_minor: parseMajorToMinor(accForm.opening_balance),
        },
      });
      setAddOpen(false);
      setAccForm({ name: "", account_type: "mobile_money", provider_name: "", account_ref: "", opening_balance: "" });
      triggerRefresh();
      showToast("Money account created.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleStartRecon(e) {
    e.preventDefault();
    try {
      const started = await apiRequest(`/businesses/${activeBusinessId}/reconciliations`, {
        method: "POST",
        body: {
          account_id: reconForm.account_id,
          counted_balance_minor: parseMajorToMinor(reconForm.counted_balance),
          notes: reconForm.notes,
        },
      });
      setActiveRecon(started);
      triggerRefresh();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleCompleteRecon(postAdjustment) {
    if (!activeRecon) return;
    try {
      await apiRequest(`/businesses/${activeBusinessId}/reconciliations/${activeRecon.id}/complete`, {
        method: "POST",
        body: { notes: reconForm.notes || activeRecon.notes, post_adjustment: postAdjustment },
      });
      setActiveRecon(null);
      setReconOpen(false);
      setReconForm((f) => ({ ...f, counted_balance: "", notes: "" }));
      triggerRefresh();
      showToast(postAdjustment ? "Cash count completed & variance adjustment posted." : "Cash count completed and recorded.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleAddMpesa(e) {
    e.preventDefault();
    try {
      await apiRequest(`/businesses/${activeBusinessId}/mpesa/transactions`, {
        method: "POST",
        body: {
          mpesa_receipt: mpesaForm.mpesa_receipt,
          phone_number: mpesaForm.phone_number,
          payer_name: mpesaForm.payer_name,
          amount_minor: parseMajorToMinor(mpesaForm.amount),
          verification_status: mpesaForm.verification_status,
        },
      });
      setMpesaModal(false);
      setMpesaForm({ mpesa_receipt: "", phone_number: "", payer_name: "", amount: "", verification_status: "customer_confirmed" });
      triggerRefresh();
      showToast("M-Pesa transaction logged.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleVerifyMpesa(mpesaTx) {
    setVerifyingId(mpesaTx.id);
    try {
      const updated = await apiRequest(`/businesses/${activeBusinessId}/mpesa/transactions/${mpesaTx.id}/verify`, {
        method: "POST",
      });
      triggerRefresh();
      if (updated.verification_status === "provider_verified") {
        showToast(`M-Pesa code ${mpesaTx.mpesa_receipt} is provider verified.`);
      } else {
        showToast(`Daraja status query submitted for ${mpesaTx.mpesa_receipt}. Waiting for Safaricom callback.`);
      }
    } catch (err) {
      showToast(err.message, "warning");
    } finally {
      setVerifyingId("");
    }
  }

  function openOpeningBalancesModal() {
    const map = {};
    accounts.forEach((a) => {
      map[a.id] = "";
    });
    setOpeningMap(map);
    setOpeningOpen(true);
  }

  async function handleSaveOpeningBalances(e) {
    e.preventDefault();
    const balances = Object.entries(openingMap)
      .map(([account_id, val]) => ({ account_id, amount_minor: parseMajorToMinor(val) }))
      .filter((b) => b.amount_minor > 0);
    if (balances.length === 0) {
      showToast("Enter at least one starting balance greater than 0.", "error");
      return;
    }
    setSavingOpening(true);
    try {
      await apiRequest(`/businesses/${activeBusinessId}/opening-balances`, {
        method: "POST",
        body: { balances },
      });
      setOpeningOpen(false);
      await loadSession();
      triggerRefresh();
      showToast("Opening balances posted cleanly against Opening Equity.");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setSavingOpening(false);
    }
  }

  async function handleParseSms() {
    if (!smsText.trim() || !activeBusinessId) return;
    setSmsBusy(true);
    try {
      const res = await apiRequest(`/businesses/${activeBusinessId}/mpesa/parse-sms`, {
        method: "POST",
        body: { sms_text: smsText.trim() },
      });
      setSmsParsed(res);
      showToast(`Parsed M-Pesa ${res.mpesa_receipt || "SMS"} (${formatMoney(res.amount_minor, curr)}).`);
    } catch (err) {
      showToast(err.message || "Could not parse M-Pesa message", "error");
    } finally {
      setSmsBusy(false);
    }
  }

  async function handlePostParsedSms() {
    if (!smsParsed || !activeBusinessId) return;
    const mpesaAcc = accounts.find((a) => a.account_type === "mobile_money" || a.account_type === "mpesa") || accounts[0];
    setSmsBusy(true);
    try {
      await apiRequest(`/businesses/${activeBusinessId}/transactions`, {
        method: "POST",
        body: {
          tx_type: smsParsed.suggested_tx_type,
          amount_minor: smsParsed.amount_minor,
          tx_date: smsParsed.tx_date,
          payment_method: "mpesa",
          account_id: mpesaAcc?.id || null,
          customer_id: smsParsed.matched_customer_id || null,
          supplier_id: smsParsed.matched_supplier_id || null,
          mpesa_reference: smsParsed.mpesa_receipt || null,
          verification_status: smsParsed.verification_status || "customer_confirmed",
          description: smsParsed.description,
          source: "mpesa_sms_parser",
        },
      });
      setSmsText("");
      setSmsParsed(null);
      triggerRefresh();
      showToast("M-Pesa SMS posted straight into your balanced ledger!");
    } catch (err) {
      showToast(err.message || "Could not post transaction", "error");
    } finally {
      setSmsBusy(false);
    }
  }

  async function handlePreviewStatement() {
    if (!stmtCsv.trim() || !activeBusinessId) return;
    setStmtBusy(true);
    try {
      const res = await apiRequest(`/businesses/${activeBusinessId}/mpesa/statement/preview`, {
        method: "POST",
        body: { csv_content: stmtCsv.trim() },
      });
      setStmtPreview(res);
    } catch (err) {
      showToast(err.message || "Could not read M-Pesa statement CSV", "error");
    } finally {
      setStmtBusy(false);
    }
  }

  async function handleCommitStatement() {
    if (!stmtCsv.trim() || !activeBusinessId) return;
    setStmtBusy(true);
    try {
      const res = await apiRequest(`/businesses/${activeBusinessId}/mpesa/statement/commit`, {
        method: "POST",
        body: { csv_content: stmtCsv.trim() },
      });
      setStmtCsv("");
      setStmtPreview(null);
      triggerRefresh();
      showToast(`Imported ${res.imported_count} M-Pesa row(s) (${res.skipped_duplicates} duplicates skipped).`);
    } catch (err) {
      showToast(err.message || "Statement import failed", "error");
    } finally {
      setStmtBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-ink">Money &amp; Cash Count</h1>
          <p className="text-sm text-stone-500">
            Track Cash Box, M-Pesa Till, and Bank accounts, move money between them, and run daily cash counts.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => openQuickRecord("account_transfer")} className="btn-secondary">
            <ArrowLeftRight className="h-4 w-4" /> Move Money
          </button>
          <button type="button" onClick={() => { setActiveRecon(null); setReconOpen(true); }} className="btn-primary">
            <ClipboardCheck className="h-4 w-4" /> Count &amp; Reconcile Cash
          </button>
        </div>
      </div>

      {/* Accounts Grid */}
      <div className="card p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-200 pb-4">
          <div>
            <div className="text-xs font-bold uppercase tracking-wider text-stone-500">Combined Cash &amp; Bank Balance</div>
            <div className="mt-1 text-3xl font-extrabold text-ink tabular-nums">{formatMoney(totalCash, curr)}</div>
          </div>
          <div className="flex flex-wrap gap-2">
            {["owner", "manager", "accountant"].includes(activeBusiness?.role) && (
              <button type="button" onClick={openOpeningBalancesModal} className="btn-secondary">
                Set Opening Balances
              </button>
            )}
            <button type="button" onClick={() => setAddOpen(true)} className="btn-secondary">
              <Plus className="h-4 w-4" /> Add Account
            </button>
          </div>
        </div>

        <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {accounts.map((acc) => (
            <div key={acc.id} className="rounded-2xl border border-stone-200 bg-paper p-4">
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-sm font-bold text-ink">{acc.name}</div>
                  <div className="text-xs text-stone-500">
                    {acc.provider_name || acc.account_type.replace("_", " ")} {acc.account_ref ? `· ${acc.account_ref}` : ""}
                  </div>
                </div>
                <Wallet className="h-4 w-4 text-forest" />
              </div>
              <div className="mt-3 text-2xl font-extrabold text-ink tabular-nums">{formatMoney(acc.balance_minor, curr)}</div>
              <div className="mt-3 flex gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setReconForm({ account_id: acc.id, counted_balance: "", notes: "", post_adjustment: false });
                    setActiveRecon(null);
                    setReconOpen(true);
                  }}
                  className="text-xs font-bold text-forest hover:underline"
                >
                  Run Cash Check &rarr;
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Reconciliation History */}
      <div className="card p-6">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-ink">Daily Cash Count History</h2>
            <p className="text-xs text-stone-500">Every physical count compared against your expected ledger balance.</p>
          </div>
        </div>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-stone-200 text-xs uppercase text-stone-500">
                <th className="pb-2.5">Date</th>
                <th className="pb-2.5">Account</th>
                <th className="pb-2.5 text-right">Expected</th>
                <th className="pb-2.5 text-right">Counted</th>
                <th className="pb-2.5 text-right">Difference</th>
                <th className="pb-2.5">Status</th>
                <th className="pb-2.5">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {recons.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-stone-500">
                    No cash checks recorded yet. Click &ldquo;Count &amp; Reconcile Cash&rdquo; above to verify your drawer.
                  </td>
                </tr>
              ) : (
                recons.map((r) => (
                  <tr key={r.id}>
                    <td className="py-3 font-medium">{r.reconciliation_date}</td>
                    <td className="py-3 font-semibold text-ink">{r.account_name}</td>
                    <td className="py-3 text-right tabular-nums">{formatMoney(r.expected_balance_minor, curr)}</td>
                    <td className="py-3 text-right tabular-nums">{formatMoney(r.counted_balance_minor, curr)}</td>
                    <td className={`py-3 text-right font-bold tabular-nums ${r.variance_minor === 0 ? "text-emerald-700" : "text-red-700"}`}>
                      {r.variance_minor === 0 ? "Exact Match" : formatMoney(r.variance_minor, curr, { showPlus: true })}
                    </td>
                    <td className="py-3"><StatusBadge status={r.status} /></td>
                    <td className="py-3 text-xs text-stone-500">{r.notes || "-"}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* M-Pesa Verification Log */}
      <div className="card p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Smartphone className="h-4 w-4 text-forest" />
              <h2 className="text-base font-bold text-ink">M-Pesa Verification Log</h2>
              {mpesaStatus && (
                <StatusBadge
                  status={mpesaStatus.live_credentials_configured ? "confirmed" : "manually_recorded"}
                  label={mpesaStatus.live_credentials_configured ? "Daraja Live Connected" : "Daraja Not Connected"}
                />
              )}
            </div>
            <p className="mt-0.5 text-xs text-stone-500">
              {mpesaStatus?.policy || "Distinguishes manually typed M-Pesa codes from independently verified provider settlements."}
            </p>
          </div>
          <button type="button" onClick={() => setMpesaModal(true)} className="btn-secondary">
            <Plus className="h-4 w-4" /> Log M-Pesa Code
          </button>
        </div>

        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-stone-200 text-xs uppercase text-stone-500">
                <th className="pb-2.5">M-Pesa Code</th>
                <th className="pb-2.5">Payer / Phone</th>
                <th className="pb-2.5 text-right">Amount</th>
                <th className="pb-2.5">Verification Level</th>
                <th className="pb-2.5">Recorded</th>
                <th className="pb-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {mpesaTxs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-6 text-center text-stone-500">No M-Pesa codes logged yet.</td>
                </tr>
              ) : (
                mpesaTxs.map((m) => (
                  <tr key={m.id}>
                    <td className="py-3 font-mono text-xs font-bold text-ink">{m.mpesa_receipt}</td>
                    <td className="py-3 text-stone-600">{m.payer_name || m.phone_number || "Walk-in customer"}</td>
                    <td className="py-3 text-right font-bold tabular-nums">{formatMoney(m.amount_minor, curr)}</td>
                    <td className="py-3">
                      <StatusBadge status={m.verification_status} />
                      {m.mismatch_reason && (
                        <div className="mt-1 text-[11px] font-medium text-red-700">{m.mismatch_reason}</div>
                      )}
                    </td>
                    <td className="py-3 text-xs text-stone-500">{m.transacted_at.slice(0, 10)}</td>
                    <td className="py-3 text-right">
                      {m.verification_status === "provider_verified" ? (
                        <span className="text-xs font-semibold text-emerald-700">Provider Verified</span>
                      ) : m.verification_status === "verification_pending" ? (
                        <span className="text-xs font-semibold text-sky-700">Awaiting Safaricom Callback</span>
                      ) : (
                        <button
                          type="button"
                          disabled={verifyingId === m.id}
                          onClick={() => handleVerifyMpesa(m)}
                          className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-forest-soft px-2.5 py-1 text-xs font-bold text-forest hover:bg-forest hover:text-white transition disabled:opacity-50"
                          title={
                            mpesaStatus?.live_credentials_configured
                              ? "Query Safaricom Daraja Transaction Status API"
                              : "Requires live Safaricom Daraja credentials on server"
                          }
                        >
                          <ShieldCheck className="h-3.5 w-3.5" />
                          {verifyingId === m.id ? "Checking..." : "Query Daraja"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Paste M-Pesa SMS + 2-Minute M-Pesa Statement CSV Tools */}
      <div className="grid gap-5 lg:grid-cols-2">
        <div className="card p-6 space-y-3">
          <div className="flex items-center gap-2">
            <MessageSquareText className="h-5 w-5 text-forest" />
            <div>
              <h2 className="text-base font-extrabold text-ink">Paste M-Pesa SMS to Record</h2>
              <p className="text-xs text-stone-500">
                Stop typing amounts manually — paste a Safaricom SMS, check the preview, and post in 1 click.
              </p>
            </div>
          </div>
          <textarea
            rows={3}
            value={smsText}
            onChange={(e) => {
              setSmsText(e.target.value);
              setSmsParsed(null);
            }}
            placeholder="e.g. SLK789XY23 Confirmed.You have received Ksh2,450.00 from MARY WANJIKU 0712345678 on 14/4/26 at 2:10 PM."
            className="input-field text-xs"
          />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={!smsText.trim() || smsBusy}
              onClick={handleParseSms}
              className="btn-secondary text-xs"
            >
              {smsBusy ? "Reading..." : "1. Read M-Pesa SMS"}
            </button>
            {smsParsed && (
              <button
                type="button"
                disabled={smsBusy || smsParsed.duplicate_receipt_warning}
                onClick={handlePostParsedSms}
                className="btn-primary text-xs"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                2. Confirm &amp; Post {formatMoney(smsParsed.amount_minor, curr)}
              </button>
            )}
          </div>
          {smsParsed && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3 text-xs text-emerald-950 space-y-1">
              <div className="font-bold">
                {smsParsed.suggested_tx_type.replaceAll("_", " ").toUpperCase()} ·{" "}
                {formatMoney(smsParsed.amount_minor, curr)} ({smsParsed.mpesa_receipt || "No Code"})
              </div>
              <div>
                {smsParsed.description} · Date: {smsParsed.tx_date}
              </div>
              {smsParsed.matched_customer_name && (
                <div className="font-semibold text-forest">Matched customer: {smsParsed.matched_customer_name}</div>
              )}
              {smsParsed.duplicate_receipt_warning && (
                <div className="font-bold text-red-700">Duplicate warning: this M-Pesa code is already recorded.</div>
              )}
            </div>
          )}
        </div>

        <div className="card p-6 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <FileSpreadsheet className="h-5 w-5 text-forest" />
              <div>
                <h2 className="text-base font-extrabold text-ink">Import M-Pesa Statement CSV</h2>
                <p className="text-xs text-stone-500">
                  Fill your dashboard in 2 minutes from a Safaricom M-Pesa CSV export (auto-skips duplicates).
                </p>
              </div>
            </div>
            <label className="btn-secondary cursor-pointer py-1.5 text-xs">
              <Upload className="h-3.5 w-3.5" /> Upload CSV
              <input
                type="file"
                accept=".csv,text/csv"
                className="hidden"
                onChange={async (e) => {
                  const f = e.target.files?.[0];
                  if (f) {
                    setStmtCsv(await f.text());
                    setStmtPreview(null);
                  }
                }}
              />
            </label>
          </div>
          <textarea
            rows={3}
            value={stmtCsv}
            onChange={(e) => {
              setStmtCsv(e.target.value);
              setStmtPreview(null);
            }}
            placeholder="Receipt No.,Completion Time,Details,Paid In,Withdrawn"
            className="input-field font-mono text-xs"
          />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={!stmtCsv.trim() || stmtBusy}
              onClick={handlePreviewStatement}
              className="btn-secondary text-xs"
            >
              {stmtBusy ? "Checking..." : "1. Preview Statement"}
            </button>
            {stmtPreview && stmtPreview.new_rows > 0 && (
              <button
                type="button"
                disabled={stmtBusy}
                onClick={handleCommitStatement}
                className="btn-primary text-xs"
              >
                2. Import {stmtPreview.new_rows} New Row(s)
              </button>
            )}
          </div>
          {stmtPreview && (
            <div className="rounded-xl border border-stone-200 bg-paper p-3 text-xs space-y-1">
              <div className="font-bold text-ink">
                {stmtPreview.new_rows} new · {stmtPreview.duplicate_rows} already imported
              </div>
              <div className="text-stone-600 tabular-nums">
                Inflows: <strong className="text-forest">{formatMoney(stmtPreview.new_inflow_minor, curr)}</strong> ·
                Outflows: <strong>{formatMoney(stmtPreview.new_outflow_minor, curr)}</strong>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Add Account Modal */}
      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Add Money Account" subtitle="Add another Cash Box, M-Pesa Till, or Bank Account.">
        <form onSubmit={handleAddAccount} className="space-y-4">
          <div>
            <label className="label-text">Account Name</label>
            <input required type="text" value={accForm.name} onChange={(e) => setAccForm({ ...accForm, name: e.target.value })} placeholder="e.g. KCB Paybill or Drawer 2" className="input-field" />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Account Type</label>
              <select value={accForm.account_type} onChange={(e) => setAccForm({ ...accForm, account_type: e.target.value })} className="input-field">
                <option value="cash">Cash Box</option>
                <option value="mobile_money">M-Pesa / Mobile Money</option>
                <option value="bank">Bank Account</option>
              </select>
            </div>
            <div>
              <label className="label-text">Starting Balance ({curr})</label>
              <input type="number" min="0" step="0.01" value={accForm.opening_balance} onChange={(e) => setAccForm({ ...accForm, opening_balance: e.target.value })} placeholder="0" className="input-field tabular-nums" />
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Provider (optional)</label>
              <input type="text" value={accForm.provider_name} onChange={(e) => setAccForm({ ...accForm, provider_name: e.target.value })} placeholder="e.g. Safaricom / Equity" className="input-field" />
            </div>
            <div>
              <label className="label-text">Till / Account Ref (optional)</label>
              <input type="text" value={accForm.account_ref} onChange={(e) => setAccForm({ ...accForm, account_ref: e.target.value })} placeholder="e.g. Till 542891" className="input-field" />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setAddOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Create Account</button>
          </div>
        </form>
      </Modal>

      {/* Cash Count Reconciliation Modal */}
      <Modal
        open={reconOpen}
        onClose={() => setReconOpen(false)}
        title="Daily Cash & M-Pesa Count Check"
        subtitle="Compare the physical money you actually have against what your shop records expect."
      >
        {!activeRecon ? (
          <form onSubmit={handleStartRecon} className="space-y-4">
            <div>
              <label className="label-text">Which account are you counting?</label>
              <select
                value={reconForm.account_id}
                onChange={(e) => setReconForm({ ...reconForm, account_id: e.target.value })}
                className="input-field"
              >
                {accounts.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} (Expected: {formatMoney(a.balance_minor, curr)})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="label-text">Actual Amount Counted ({curr})</label>
              <input
                type="number"
                step="0.01"
                required
                value={reconForm.counted_balance}
                onChange={(e) => setReconForm({ ...reconForm, counted_balance: e.target.value })}
                placeholder="Enter exact cash / M-Pesa balance"
                className="input-field text-lg font-bold tabular-nums"
              />
            </div>
            <div>
              <label className="label-text">Notes (optional)</label>
              <input
                type="text"
                value={reconForm.notes}
                onChange={(e) => setReconForm({ ...reconForm, notes: e.target.value })}
                placeholder="e.g. Evening shift count"
                className="input-field"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setReconOpen(false)} className="btn-secondary">Cancel</button>
              <button type="submit" className="btn-primary">Check Difference</button>
            </div>
          </form>
        ) : (
          <div className="space-y-4">
            <div className={`rounded-2xl border p-5 ${activeRecon.variance_minor === 0 ? "border-emerald-200 bg-emerald-50" : "border-amber-200 bg-amber-50"}`}>
              <div className="text-xs font-bold uppercase tracking-wider text-stone-600">
                {activeRecon.account_name} — Comparison Result
              </div>
              <div className="mt-3 grid grid-cols-3 gap-3 text-center">
                <div className="rounded-xl bg-white p-3">
                  <div className="text-[11px] text-stone-500">Expected</div>
                  <div className="mt-1 text-sm font-bold tabular-nums">{formatMoney(activeRecon.expected_balance_minor, curr)}</div>
                </div>
                <div className="rounded-xl bg-white p-3">
                  <div className="text-[11px] text-stone-500">Counted</div>
                  <div className="mt-1 text-sm font-bold tabular-nums">{formatMoney(activeRecon.counted_balance_minor, curr)}</div>
                </div>
                <div className="rounded-xl bg-white p-3">
                  <div className="text-[11px] text-stone-500">Difference</div>
                  <div className={`mt-1 text-sm font-extrabold tabular-nums ${activeRecon.variance_minor === 0 ? "text-emerald-700" : "text-red-700"}`}>
                    {activeRecon.variance_minor === 0 ? formatMoney(0, curr) : formatMoney(activeRecon.variance_minor, curr, { showPlus: true })}
                  </div>
                </div>
              </div>
              <p className="mt-3 text-xs text-stone-700">
                {activeRecon.variance_minor === 0
                  ? "Great news! Your physical cash matches your recorded transactions to the exact shilling."
                  : activeRecon.variance_minor < 0
                  ? "Your drawer has less money than expected. Check for an unrecorded expense or withdrawal, or record an official Cash Shortage adjustment."
                  : "Your drawer has more money than expected. Check for an unrecorded cash sale, or record a Cash Overage adjustment."}
              </p>
            </div>

            <div className="flex flex-wrap justify-end gap-2">
              {activeRecon.variance_minor !== 0 && (
                <button type="button" onClick={() => handleCompleteRecon(true)} className="btn-secondary">
                  Complete &amp; Post Cash Variance Adjustment
                </button>
              )}
              <button type="button" onClick={() => handleCompleteRecon(false)} className="btn-primary">
                <CheckCircle2 className="h-4 w-4" /> Save Cash Check
              </button>
            </div>
          </div>
        )}
      </Modal>

      {/* Log M-Pesa Reference Modal */}
      <Modal open={mpesaModal} onClose={() => setMpesaModal(false)} title="Log M-Pesa Transaction">
        <form onSubmit={handleAddMpesa} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">M-Pesa Code</label>
              <input required type="text" value={mpesaForm.mpesa_receipt} onChange={(e) => setMpesaForm({ ...mpesaForm, mpesa_receipt: e.target.value })} placeholder="e.g. SJQ82K1L9P" className="input-field uppercase" />
            </div>
            <div>
              <label className="label-text">Amount ({curr})</label>
              <input required type="number" step="0.01" min="1" value={mpesaForm.amount} onChange={(e) => setMpesaForm({ ...mpesaForm, amount: e.target.value })} className="input-field tabular-nums" />
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Customer Name (optional)</label>
              <input type="text" value={mpesaForm.payer_name} onChange={(e) => setMpesaForm({ ...mpesaForm, payer_name: e.target.value })} className="input-field" />
            </div>
            <div>
              <label className="label-text">Phone Number (optional)</label>
              <input type="text" value={mpesaForm.phone_number} onChange={(e) => setMpesaForm({ ...mpesaForm, phone_number: e.target.value })} className="input-field" />
            </div>
          </div>
          <div>
            <label className="label-text">Verification Level</label>
            <select value={mpesaForm.verification_status} onChange={(e) => setMpesaForm({ ...mpesaForm, verification_status: e.target.value })} className="input-field">
              <option value="manually_recorded">Manually Recorded (typed code only)</option>
              <option value="customer_confirmed">Customer Confirmed (SMS seen on phone)</option>
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setMpesaModal(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save M-Pesa Record</button>
          </div>
        </form>
      </Modal>

      {/* Set Opening Balances Modal */}
      <Modal
        open={openingOpen}
        onClose={() => setOpeningOpen(false)}
        title="Set Starting Cash & Bank Balances"
        subtitle="Post starting cash on hand, M-Pesa float, or bank balances against Opening Equity. Never counted as sales."
      >
        <form onSubmit={handleSaveOpeningBalances} className="space-y-4">
          <div className="space-y-3">
            {accounts.map((acc) => (
              <div key={acc.id} className="flex items-center justify-between gap-4 rounded-xl border border-stone-200 bg-paper px-4 py-3">
                <div>
                  <div className="text-sm font-bold text-ink">{acc.name}</div>
                  <div className="text-xs text-stone-500">Current: {formatMoney(acc.balance_minor, curr)}</div>
                </div>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  placeholder={`Add opening (${curr})`}
                  value={openingMap[acc.id] || ""}
                  onChange={(e) => setOpeningMap((prev) => ({ ...prev, [acc.id]: e.target.value }))}
                  className="input-field w-40 text-right font-bold tabular-nums"
                />
              </div>
            ))}
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setOpeningOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={savingOpening} className="btn-primary">
              {savingOpening ? "Posting..." : "Post Opening Balances"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
