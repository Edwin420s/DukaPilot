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

