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

