"use client";

import { useEffect, useState } from "react";
import { BookOpen, Eye, Paperclip, Plus, RefreshCw, RotateCcw, Search, Trash2, Upload, WifiOff } from "lucide-react";
import { apiRequest, downloadFileFromApi } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney, parseMajorToMinor } from "@/lib/money";
import StatusBadge from "@/components/ui/StatusBadge";
import Modal from "@/components/ui/Modal";
import { removeOfflineOperation, updateOfflineOperation } from "@/lib/offlineStore";

export default function TransactionsPage() {
  const {
    activeBusiness,
    activeBusinessId,
    openQuickRecord,
    pendingOps,
    refreshPendingOps,
    syncOfflineNow,
    effectiveOnline,
    syncing,
    refreshTick,
    triggerRefresh,
    showToast,
    t,
  } = useApp();

  const [tab, setTab] = useState("confirmed"); // confirmed | offline | journal
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState("");
  const [txTypeFilter, setTxTypeFilter] = useState("");
  const [loading, setLoading] = useState(true);

  // Transaction details modal (with balanced double-entry journal lines)
  const [detailTx, setDetailTx] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  // Accounting journal tab state
  const [journalEntries, setJournalEntries] = useState([]);
  const [allAccounts, setAllAccounts] = useState([]);
  const [manualModalOpen, setManualModalOpen] = useState(false);
  const [manualForm, setManualForm] = useState({
    reference: "",
    description: "",
    entry_date: new Date().toISOString().slice(0, 10),
    lines: [
      { account_id: "", debit: "", credit: "", memo: "" },
      { account_id: "", debit: "", credit: "", memo: "" },
    ],
  });
  const [postingJournal, setPostingJournal] = useState(false);
  const [reverseJournalTarget, setReverseJournalTarget] = useState(null);
  const [reverseJournalReason, setReverseJournalReason] = useState("");

  // Reversal modal
  const [reverseTarget, setReverseTarget] = useState(null);
  const [reverseReason, setReverseReason] = useState("");
  const [reversing, setReversing] = useState(false);

  // Receipt upload modal
  const [attachTarget, setAttachTarget] = useState(null);
  const [uploading, setUploading] = useState(false);

  useEffect(() => {
    if (!activeBusinessId) return;
    let alive = true;
    async function load() {
      setLoading(true);
      try {
        const params = new URLSearchParams();
        params.set("limit", "100");
        if (search.trim()) params.set("search", search.trim());
        if (txTypeFilter) params.set("tx_type", txTypeFilter);
        const [res, jEntries, accs] = await Promise.all([
          apiRequest(`/businesses/${activeBusinessId}/transactions?${params.toString()}`),
          apiRequest(`/businesses/${activeBusinessId}/journal-entries`).catch(() => []),
          apiRequest(`/businesses/${activeBusinessId}/accounts`).catch(() => []),
        ]);
        if (!alive) return;
        setItems(res.items || []);
        setTotal(res.total || 0);
        setJournalEntries(jEntries || []);
        setAllAccounts(accs || []);
      } catch {
        // offline fallback
      } finally {
        if (alive) setLoading(false);
      }
    }
    load();
    return () => { alive = false; };
  }, [activeBusinessId, search, txTypeFilter, refreshTick]);

  const curr = activeBusiness?.currency || "KES";
  const canReverse = ["owner", "manager", "accountant"].includes(activeBusiness?.role);
  const canPostJournal = ["owner", "accountant"].includes(activeBusiness?.role);

  async function openTxDetails(txId) {
    setLoadingDetail(true);
    try {
      const full = await apiRequest(`/businesses/${activeBusinessId}/transactions/${txId}`);
      setDetailTx(full);
    } catch (err) {
      showToast(err.message || "Could not load transaction details", "error");
    } finally {
      setLoadingDetail(false);
    }
  }

  function openManualJournalModal() {
    const firstAcc = allAccounts[0]?.id || "";
    const secondAcc = allAccounts[1]?.id || firstAcc;
    setManualForm({
      reference: `JE-${new Date().toISOString().slice(0, 10).replace(/-/g, "")}`,
      description: "",
      entry_date: new Date().toISOString().slice(0, 10),
      lines: [
        { account_id: firstAcc, debit: "", credit: "", memo: "" },
        { account_id: secondAcc, debit: "", credit: "", memo: "" },
      ],
    });
    setManualModalOpen(true);
  }

  async function handlePostManualJournal(e) {
    e.preventDefault();
    const lines = manualForm.lines
      .filter((ln) => ln.account_id && (parseMajorToMinor(ln.debit) > 0 || parseMajorToMinor(ln.credit) > 0))
      .map((ln) => ({
        account_id: ln.account_id,
        debit_minor: parseMajorToMinor(ln.debit),
        credit_minor: parseMajorToMinor(ln.credit),
        memo: ln.memo || "",
      }));
    const totDebit = lines.reduce((s, l) => s + l.debit_minor, 0);
    const totCredit = lines.reduce((s, l) => s + l.credit_minor, 0);
    if (lines.length < 2 || totDebit <= 0 || totDebit !== totCredit) {
      showToast("Journal entry must have at least 2 lines where total debits equal total credits.", "error");
      return;
    }
    setPostingJournal(true);
    try {
      await apiRequest(`/businesses/${activeBusinessId}/journal-entries`, {
        method: "POST",
        body: {
          reference: manualForm.reference,
          description: manualForm.description,
          entry_date: manualForm.entry_date,
          currency: curr,
          lines,
        },
      });
      setManualModalOpen(false);
      triggerRefresh();
      showToast("Manual journal entry posted to ledger.");
    } catch (err) {
      showToast(err.message || "Could not post journal entry", "error");
    } finally {
      setPostingJournal(false);
    }
  }

  async function handleReverseJournal(e) {
    e.preventDefault();
    if (!reverseJournalTarget) return;
    try {
      await apiRequest(`/businesses/${activeBusinessId}/journal-entries/${reverseJournalTarget.id}/reverse`, {
        method: "POST",
        body: { reason: reverseJournalReason },
      });
      setReverseJournalTarget(null);
      setReverseJournalReason("");
      triggerRefresh();
      showToast("Journal entry reversed cleanly with an opposite mirror entry.");
    } catch (err) {
      showToast(err.message || "Could not reverse journal entry", "error");
    }
  }

  async function handleReverse(e) {
    e.preventDefault();
    if (!reverseTarget) return;
    setReversing(true);
    try {
      await apiRequest(`/businesses/${activeBusinessId}/transactions/${reverseTarget.id}/reverse`, {
        method: "POST",
        body: { reason: reverseReason },
      });
      setReverseTarget(null);
      setReverseReason("");
      triggerRefresh();
      showToast("Transaction reversed cleanly. Original entry preserved in audit trail.");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setReversing(false);
    }
  }

  async function handleReceiptUpload(e) {
    const file = e.target.files?.[0];
    if (!file || !attachTarget) return;
    setUploading(true);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("transaction_id", attachTarget.id);
      await apiRequest(`/businesses/${activeBusinessId}/attachments`, {
        method: "POST",
        body: form,
        isFormData: true,
      });
      setAttachTarget(null);
      triggerRefresh();
      showToast("Receipt uploaded and attached.");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setUploading(false);
    }
  }

  async function submitDraftToSync(op) {
    await updateOfflineOperation({ ...op, status: "pending_sync", error_message: "" });
    await refreshPendingOps(activeBusinessId);
    if (effectiveOnline) {
      await syncOfflineNow();
    } else {
      showToast("Queued for sync when internet reconnects.", "warning");
    }
  }

  async function discardOfflineOp(opId) {
    await removeOfflineOperation(opId);
    await refreshPendingOps(activeBusinessId);
    showToast("Removed local offline entry.");
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-ink">Shop Activity &amp; Transactions</h1>
          <p className="text-sm text-stone-500">
            Search your verified transaction history, attach receipts, reverse mistakes cleanly, or review offline drafts.
          </p>
        </div>
        <button type="button" onClick={() => openQuickRecord("cash_sale")} className="btn-primary">
          <Plus className="h-4 w-4" /> Record Activity
        </button>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-xl border border-stone-200 bg-white p-1">
          <button
            type="button"
            onClick={() => setTab("confirmed")}
            className={`rounded-lg px-4 py-2 text-xs font-bold transition ${
              tab === "confirmed" ? "bg-forest text-white" : "text-stone-600 hover:text-ink"
            }`}
          >
            Confirmed Ledger ({total})
          </button>
          <button
            type="button"
            onClick={() => setTab("offline")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs font-bold transition ${
              tab === "offline" ? "bg-forest text-white" : "text-stone-600 hover:text-ink"
            }`}
          >
            <WifiOff className="h-3.5 w-3.5" />
            Offline Queue &amp; Drafts ({pendingOps.length})
          </button>
          <button
            type="button"
            onClick={() => setTab("journal")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs font-bold transition ${
              tab === "journal" ? "bg-forest text-white" : "text-stone-600 hover:text-ink"
            }`}
          >
            <BookOpen className="h-3.5 w-3.5" />
            Accounting Journal ({journalEntries.length})
          </button>
        </div>

        {tab === "offline" && pendingOps.length > 0 && effectiveOnline && (
          <button type="button" onClick={syncOfflineNow} disabled={syncing} className="btn-primary">
            <RefreshCw className={`h-4 w-4 ${syncing ? "animate-spin" : ""}`} />
            {syncing ? "Syncing..." : "Sync Pending Entries Now"}
          </button>
        )}
        {tab === "journal" && canPostJournal && (
          <button type="button" onClick={openManualJournalModal} className="btn-primary">
            <Plus className="h-4 w-4" /> Post Manual Journal Entry
          </button>
        )}
      </div>

      {tab === "confirmed" ? (
        <div className="card p-5">
          <div className="flex flex-wrap gap-3">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-stone-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search description, reference, or M-Pesa code..."
                className="input-field pl-10"
              />
            </div>
            <select
              value={txTypeFilter}
              onChange={(e) => setTxTypeFilter(e.target.value)}
              className="input-field w-full sm:w-56"
            >
              <option value="">All Activity Types</option>
              <option value="cash_sale">Cash / M-Pesa Sales</option>
              <option value="credit_sale">Credit Sales</option>
              <option value="customer_payment">Customer Repayments</option>
              <option value="expense">Shop Expenses</option>
              <option value="stock_purchase">Stock Purchases</option>
              <option value="supplier_payment">Supplier Payments</option>
              <option value="owner_withdrawal">Personal Withdrawals</option>
              <option value="owner_contribution">Owner Deposits</option>
              <option value="account_transfer">Account Transfers</option>
            </select>
          </div>

          <div className="mt-5 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-stone-200 text-xs uppercase text-stone-500">
                  <th className="pb-2.5">Date</th>
                  <th className="pb-2.5">Details</th>
                  <th className="pb-2.5">Type &amp; Method</th>
                  <th className="pb-2.5 text-right">Amount</th>
                  <th className="pb-2.5">Status</th>
                  <th className="pb-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {loading && items.length === 0 ? (
                  <tr><td colSpan={6} className="py-8 text-center text-stone-500">Loading activity...</td></tr>
                ) : items.length === 0 ? (
                  <tr><td colSpan={6} className="py-8 text-center text-stone-500">No matching transactions found.</td></tr>
                ) : (
                  items.map((tx) => {
                    const isInflow = ["cash_sale", "customer_payment", "other_income", "owner_contribution"].includes(tx.tx_type);
                    return (
                      <tr key={tx.id} className="hover:bg-stone-50/70">
                        <td className="py-3 whitespace-nowrap text-xs font-medium text-stone-600">{tx.tx_date}</td>
                        <td className="py-3">
                          <div className="font-semibold text-ink">{tx.description}</div>
                          <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-stone-500">
                            <span className="font-mono">{tx.reference}</span>
                            {tx.customer_name && <span>· Customer: {tx.customer_name}</span>}
                            {tx.supplier_name && <span>· Supplier: {tx.supplier_name}</span>}
                            {tx.mpesa_reference && <span>· M-Pesa: {tx.mpesa_reference}</span>}
                          </div>
                          {tx.attachments?.length > 0 && (
                            <div className="mt-1 flex flex-wrap gap-1.5">
                              {tx.attachments.map((att) => (
                                <button
                                  key={att.id}
                                  type="button"
                                  onClick={() => downloadFileFromApi(att.download_url, att.filename)}
                                  className="inline-flex items-center gap-1 rounded-md bg-stone-100 px-2 py-0.5 text-[11px] font-medium text-forest hover:bg-forest-soft"
                                >
                                  <Paperclip className="h-3 w-3" /> {att.filename}
                                </button>
                              ))}
                            </div>
                          )}
                        </td>
                        <td className="py-3">
                          <div className="text-xs font-semibold text-stone-700">{t(`txTypes.${tx.tx_type}`)}</div>
                          <div className="text-[11px] uppercase text-stone-400">
                            {tx.account_name || tx.payment_method}
                          </div>
                        </td>
                        <td className={`py-3 text-right font-bold tabular-nums ${tx.status === "reversed" ? "text-stone-400 line-through" : isInflow ? "text-emerald-700" : "text-ink"}`}>
                          {isInflow ? "+" : "-"} {formatMoney(tx.amount_minor, curr)}
                        </td>
                        <td className="py-3">
                          <div className="flex flex-col gap-1 items-start">
                            <StatusBadge status={tx.status} />
                            {tx.mpesa_reference && tx.status === "confirmed" && (
                              <StatusBadge status={tx.verification_status} />
                            )}
                          </div>
                        </td>
                        <td className="py-3 text-right">
                          <div className="inline-flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => openTxDetails(tx.id)}
                              className="rounded-lg p-1.5 text-stone-500 hover:bg-stone-100 hover:text-forest"
                              title="View Ledger Details"
                            >
                              <Eye className="h-4 w-4" />
                            </button>
                            {tx.status === "confirmed" && (
                              <button
                                type="button"
                                onClick={() => setAttachTarget(tx)}
                                className="rounded-lg p-1.5 text-stone-500 hover:bg-stone-100 hover:text-forest"
                                title="Attach Receipt"
                              >
                                <Paperclip className="h-4 w-4" />
                              </button>
                            )}
                            {canReverse && tx.status === "confirmed" && (
                              <button
                                type="button"
                                onClick={() => { setReverseTarget(tx); setReverseReason(""); }}
                                className="rounded-lg p-1.5 text-stone-500 hover:bg-red-50 hover:text-red-700"
                                title="Reverse Transaction"
                              >
                                <RotateCcw className="h-4 w-4" />
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      ) : tab === "offline" ? (
        <div className="card p-6">
          <div className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-950">
            <strong>Important:</strong> Offline entries and drafts are stored locally on this phone/browser and are <strong>not confirmed accounting records</strong> until synced with the server.
          </div>
          {pendingOps.length === 0 ? (
            <div className="py-10 text-center text-sm text-stone-500">
              No offline drafts or pending entries. Toggle &ldquo;Simulate Offline Mode&rdquo; in the top bar to test offline recording anytime!
            </div>
          ) : (
            <div className="space-y-3">
              {pendingOps.map((op) => (
                <div key={op.client_operation_id} className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-stone-200 bg-paper p-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-ink">{op.payload?.description || op.payload?.tx_type}</span>
                      <StatusBadge status={op.status} />
                    </div>
                    <div className="mt-1 text-xs text-stone-600">
                      Amount: <strong>{formatMoney(op.payload?.amount_minor || 0, curr)}</strong> · Method: {op.payload?.payment_method} · Created {op.created_at?.slice(0, 16).replace("T", " ")}
                    </div>
                    {op.error_message && (
                      <div className="mt-1.5 text-xs font-semibold text-red-700">Attention: {op.error_message}</div>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <button type="button" onClick={() => submitDraftToSync(op)} className="btn-primary text-xs">
                      <RefreshCw className="h-3.5 w-3.5" /> {op.status === "draft" ? "Submit & Sync" : "Retry Sync"}
                    </button>
                    <button type="button" onClick={() => discardOfflineOp(op.client_operation_id)} className="btn-secondary text-xs text-red-700">
                      <Trash2 className="h-3.5 w-3.5" /> Discard
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : (
        <div className="card p-6 space-y-4">
          <div className="rounded-xl border border-emerald-200 bg-forest-soft px-4 py-3 text-xs text-forest">
            Every shop transaction automatically creates a balanced double-entry journal record below. Accountants and owners can review exact debit/credit postings or post manual adjustments.
          </div>
          {journalEntries.length === 0 ? (
            <div className="py-8 text-center text-sm text-stone-500">No journal entries posted yet.</div>
          ) : (
            <div className="space-y-3">
              {journalEntries.map((je) => (
                <div key={je.id} className="rounded-2xl border border-stone-200 bg-paper p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-stone-200 pb-2.5">
                    <div>
                      <span className="font-mono text-xs font-bold text-forest">{je.reference}</span>
                      <span className="mx-2 text-stone-300">·</span>
                      <span className="text-sm font-bold text-ink">{je.description}</span>
                      <span className="ml-2 text-xs text-stone-500">({je.entry_date})</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge status={je.status} />
                      {canPostJournal && je.status === "posted" && !je.reversed_by_entry_id && (
                        <button
                          type="button"
                          onClick={() => { setReverseJournalTarget(je); setReverseJournalReason(""); }}
                          className="inline-flex items-center gap-1 rounded-lg border border-stone-200 bg-white px-2.5 py-1 text-xs font-semibold text-red-700 hover:bg-red-50"
                        >
                          <RotateCcw className="h-3 w-3" /> Reverse
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="mt-2.5 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="text-[11px] uppercase text-stone-500">
                        <tr>
                          <th className="pb-1">Account</th>
                          <th className="pb-1">Memo</th>
                          <th className="pb-1 text-right">Debit</th>
                          <th className="pb-1 text-right">Credit</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-stone-200/60">
                        {je.lines.map((ln, idx) => (
                          <tr key={idx}>
                            <td className="py-1.5 font-semibold text-ink">{ln.account_name}</td>
                            <td className="py-1.5 text-stone-500">{ln.memo || "-"}</td>
                            <td className="py-1.5 text-right font-semibold tabular-nums">{ln.debit_minor ? formatMoney(ln.debit_minor, je.currency || curr) : "-"}</td>
                            <td className="py-1.5 text-right font-semibold tabular-nums">{ln.credit_minor ? formatMoney(ln.credit_minor, je.currency || curr) : "-"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Controlled Reversal Modal */}
      <Modal
        open={!!reverseTarget}
        onClose={() => setReverseTarget(null)}
        title="Reverse Recorded Transaction"
        subtitle="Posted financial records are never silently deleted. Reversing posts an exact equal-and-opposite entry and restores balances and stock."
      >
        {reverseTarget && (
          <form onSubmit={handleReverse} className="space-y-4">
            <div className="rounded-xl bg-stone-50 p-4 text-sm">
              <div className="font-bold text-ink">{reverseTarget.description}</div>
              <div className="mt-1 text-xs text-stone-600">
                Reference: {reverseTarget.reference} · Amount: {formatMoney(reverseTarget.amount_minor, curr)}
              </div>
            </div>
            <div>
              <label className="label-text">Reason for Reversal (saved in audit log)</label>
              <input
                type="text"
                required
                minLength={3}
                value={reverseReason}
                onChange={(e) => setReverseReason(e.target.value)}
                placeholder="e.g. Wrong amount entered, customer returned item..."
                className="input-field"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setReverseTarget(null)} className="btn-secondary">Cancel</button>
              <button type="submit" disabled={reversing} className="btn-danger">
                {reversing ? "Reversing..." : "Confirm Reversal"}
              </button>
            </div>
          </form>
        )}
      </Modal>

      {/* Attach Receipt Modal */}
      <Modal
        open={!!attachTarget}
        onClose={() => setAttachTarget(null)}
        title="Attach Receipt or Photo"
        subtitle="Upload a JPG, PNG, WebP, or PDF receipt (up to 5 MB)."
      >
        {attachTarget && (
          <div className="space-y-4">
            <div className="rounded-xl bg-stone-50 p-3 text-sm font-medium text-ink">
              {attachTarget.description} ({formatMoney(attachTarget.amount_minor, curr)})
            </div>
            <label className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-stone-300 bg-paper px-6 py-8 text-center hover:border-forest">
              <Upload className="h-6 w-6 text-forest" />
              <span className="mt-2 text-sm font-bold text-ink">
                {uploading ? "Uploading..." : "Click to choose a receipt file"}
              </span>
              <span className="mt-1 text-xs text-stone-500">JPG, PNG, WebP or PDF</span>
              <input type="file" accept="image/*,application/pdf" className="hidden" onChange={handleReceiptUpload} disabled={uploading} />
            </label>
          </div>
        )}
      </Modal>

      {/* Transaction Details & Double-Entry Breakdown Modal */}
      <Modal
        open={!!detailTx || loadingDetail}
        onClose={() => setDetailTx(null)}
        title={detailTx ? `Transaction Details — ${detailTx.reference}` : "Loading Transaction..."}
        subtitle={detailTx ? `${detailTx.tx_date} · ${t(`txTypes.${detailTx.tx_type}`)}` : ""}
        maxWidth="max-w-2xl"
      >
        {loadingDetail && !detailTx ? (
          <div className="py-6 text-center text-sm text-stone-500">Loading ledger lines...</div>
        ) : detailTx ? (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 rounded-2xl bg-paper p-4 text-xs sm:grid-cols-3">
              <div>
                <div className="text-stone-500">Amount</div>
                <div className="mt-0.5 text-base font-extrabold text-ink tabular-nums">
                  {formatMoney(detailTx.amount_minor, curr)}
                </div>
              </div>
              <div>
                <div className="text-stone-500">Payment Method</div>
                <div className="mt-0.5 font-bold uppercase text-ink">{detailTx.account_name || detailTx.payment_method}</div>
              </div>
              <div>
                <div className="text-stone-500">Status</div>
                <div className="mt-0.5"><StatusBadge status={detailTx.status} /></div>
              </div>
              <div className="col-span-2 sm:col-span-3">
                <div className="text-stone-500">Description</div>
                <div className="mt-0.5 font-semibold text-ink">{detailTx.description}</div>
              </div>
              {detailTx.mpesa_reference && (
                <div>
                  <div className="text-stone-500">M-Pesa Code</div>
                  <div className="mt-0.5 font-mono font-bold text-ink">{detailTx.mpesa_reference}</div>
                </div>
              )}
              {detailTx.customer_name && (
                <div>
                  <div className="text-stone-500">Customer</div>
                  <div className="mt-0.5 font-semibold text-ink">{detailTx.customer_name}</div>
                </div>
              )}
              {detailTx.supplier_name && (
                <div>
                  <div className="text-stone-500">Supplier</div>
                  <div className="mt-0.5 font-semibold text-ink">{detailTx.supplier_name}</div>
                </div>
              )}
            </div>

            {detailTx.journal_lines?.length > 0 && (
              <div>
                <div className="mb-2 text-xs font-bold uppercase tracking-wider text-stone-500">
                  Balanced Double-Entry Ledger Lines
                </div>
                <div className="overflow-x-auto rounded-xl border border-stone-200">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-stone-200 bg-paper uppercase text-stone-500">
                      <tr>
                        <th className="px-3 py-2">Account</th>
                        <th className="px-3 py-2">Memo</th>
                        <th className="px-3 py-2 text-right">Debit</th>
                        <th className="px-3 py-2 text-right">Credit</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-stone-100">
                      {detailTx.journal_lines.map((ln, idx) => (
                        <tr key={idx}>
                          <td className="px-3 py-2 font-semibold text-ink">{ln.account_name}</td>
                          <td className="px-3 py-2 text-stone-500">{ln.memo || "-"}</td>
                          <td className="px-3 py-2 text-right font-semibold tabular-nums">
                            {ln.debit_minor ? formatMoney(ln.debit_minor, curr) : "-"}
                          </td>
                          <td className="px-3 py-2 text-right font-semibold tabular-nums">
                            {ln.credit_minor ? formatMoney(ln.credit_minor, curr) : "-"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            <div className="flex justify-end">
              <button type="button" onClick={() => setDetailTx(null)} className="btn-primary">Close</button>
            </div>
          </div>
        ) : null}
      </Modal>

      {/* Post Manual Journal Entry Modal (Accountants & Owners) */}
      <Modal
        open={manualModalOpen}
        onClose={() => setManualModalOpen(false)}
        title="Post Manual Journal Entry"
        subtitle="Debits must strictly equal credits in exact currency units."
        maxWidth="max-w-2xl"
      >
        <form onSubmit={handlePostManualJournal} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="label-text">Reference</label>
              <input
                required
                type="text"
                value={manualForm.reference}
                onChange={(e) => setManualForm({ ...manualForm, reference: e.target.value })}
                className="input-field font-mono"
              />
            </div>
            <div>
              <label className="label-text">Entry Date</label>
              <input
                required
                type="date"
                value={manualForm.entry_date}
                onChange={(e) => setManualForm({ ...manualForm, entry_date: e.target.value })}
                className="input-field"
              />
            </div>
            <div>
              <label className="label-text">Description</label>
              <input
                required
                type="text"
                value={manualForm.description}
                onChange={(e) => setManualForm({ ...manualForm, description: e.target.value })}
                placeholder="e.g. Month-end accrual"
                className="input-field"
              />
            </div>
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="label-text">Journal Lines</span>
              <button
                type="button"
                onClick={() =>
                  setManualForm((prev) => ({
                    ...prev,
                    lines: [...prev.lines, { account_id: allAccounts[0]?.id || "", debit: "", credit: "", memo: "" }],
                  }))
                }
                className="text-xs font-bold text-forest hover:underline"
              >
                + Add Line
              </button>
            </div>
            {manualForm.lines.map((ln, idx) => (
              <div key={idx} className="grid gap-2 rounded-xl border border-stone-200 bg-paper p-2.5 sm:grid-cols-12">
                <select
                  value={ln.account_id}
                  onChange={(e) => {
                    const next = [...manualForm.lines];
                    next[idx] = { ...next[idx], account_id: e.target.value };
                    setManualForm({ ...manualForm, lines: next });
                  }}
                  className="input-field sm:col-span-5 text-xs"
                >
                  {allAccounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.code} — {a.name}
                    </option>
                  ))}
                </select>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  placeholder="Debit"
                  value={ln.debit}
                  onChange={(e) => {
                    const next = [...manualForm.lines];
                    next[idx] = { ...next[idx], debit: e.target.value, credit: e.target.value ? "" : next[idx].credit };
                    setManualForm({ ...manualForm, lines: next });
                  }}
                  className="input-field sm:col-span-2 text-xs tabular-nums"
                />
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  placeholder="Credit"
                  value={ln.credit}
                  onChange={(e) => {
                    const next = [...manualForm.lines];
                    next[idx] = { ...next[idx], credit: e.target.value, debit: e.target.value ? "" : next[idx].debit };
                    setManualForm({ ...manualForm, lines: next });
                  }}
                  className="input-field sm:col-span-2 text-xs tabular-nums"
                />
                <input
                  type="text"
                  placeholder="Memo"
                  value={ln.memo}
                  onChange={(e) => {
                    const next = [...manualForm.lines];
                    next[idx] = { ...next[idx], memo: e.target.value };
                    setManualForm({ ...manualForm, lines: next });
                  }}
                  className="input-field sm:col-span-3 text-xs"
                />
              </div>
            ))}
            {(() => {
              const td = manualForm.lines.reduce((s, l) => s + parseMajorToMinor(l.debit), 0);
              const tc = manualForm.lines.reduce((s, l) => s + parseMajorToMinor(l.credit), 0);
              const balanced = td > 0 && td === tc;
              return (
                <div className={`flex items-center justify-between rounded-xl px-4 py-2 text-xs font-bold ${balanced ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-900"}`}>
                  <span>Debits: {formatMoney(td, curr)} · Credits: {formatMoney(tc, curr)}</span>
                  <span>{balanced ? "Balanced" : "Must Balance"}</span>
                </div>
              );
            })()}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setManualModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={postingJournal} className="btn-primary">
              {postingJournal ? "Posting..." : "Post Journal Entry"}
            </button>
          </div>
        </form>
      </Modal>

      {/* Reverse Manual Journal Entry Modal */}
      <Modal
        open={!!reverseJournalTarget}
        onClose={() => setReverseJournalTarget(null)}
        title="Reverse Journal Entry"
        subtitle={reverseJournalTarget ? `Creates an opposite mirror entry for ${reverseJournalTarget.reference}.` : ""}
      >
        <form onSubmit={handleReverseJournal} className="space-y-4">
          <div>
            <label className="label-text">Reason for Reversal</label>
            <input
              required
              minLength={3}
              type="text"
              value={reverseJournalReason}
              onChange={(e) => setReverseJournalReason(e.target.value)}
              placeholder="e.g. Correcting accrual account"
              className="input-field"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setReverseJournalTarget(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-danger">Confirm Reversal</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
