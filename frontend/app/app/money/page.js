"use client";

import { useEffect, useState } from "react";
import { ArrowLeftRight, CheckCircle2, ClipboardCheck, Plus, ShieldCheck, Smartphone, Wallet } from "lucide-react";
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
      await apiRequest(`/businesses/${activeBusinessId}/mpesa/transactions/${mpesaTx.id}/verify`, {
        method: "POST",
      });
      triggerRefresh();
      showToast(`M-Pesa code ${mpesaTx.mpesa_receipt} verified via Daraja adapter.`);
    } catch (err) {
      showToast(err.message, "error");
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

