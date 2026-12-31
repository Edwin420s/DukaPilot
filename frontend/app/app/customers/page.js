"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Banknote, BellRing, FileText, HandCoins, Pencil, Plus, Printer, Users } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney, parseMajorToMinor } from "@/lib/money";
import MetricCard from "@/components/ui/MetricCard";
import StatusBadge from "@/components/ui/StatusBadge";
import Modal from "@/components/ui/Modal";
import EmptyState from "@/components/ui/EmptyState";

export default function CustomersPage() {
  const { activeBusiness, activeBusinessId, openQuickRecord, refreshTick, triggerRefresh, showToast } = useApp();
  const [customers, setCustomers] = useState([]);
  const [accounts, setAccounts] = useState([]);
  const [loading, setLoading] = useState(true);

  const [addOpen, setAddOpen] = useState(false);
  const [cForm, setCForm] = useState({ name: "", phone: "", email: "", credit_limit: "", notes: "" });

  const [payTarget, setPayTarget] = useState(null);
  const [payForm, setPayForm] = useState({ amount: "", account_id: "", payment_method: "mpesa", mpesa_reference: "", notes: "" });

  const [statement, setStatement] = useState(null);
  const [disputeTarget, setDisputeTarget] = useState(null);
  const [disputeNote, setDisputeNote] = useState("");

  const [editTarget, setEditTarget] = useState(null);
  const [editForm, setEditForm] = useState({ name: "", phone: "", email: "", credit_limit: "", notes: "" });

  useEffect(() => {
    if (!activeBusinessId) return;
    let alive = true;
    async function load() {
      setLoading(true);
      try {
        const [c, a] = await Promise.all([
          apiRequest(`/businesses/${activeBusinessId}/customers`),
          apiRequest(`/businesses/${activeBusinessId}/accounts?payment_only=true`),
        ]);
        if (!alive) return;
        setCustomers(c);
        setAccounts(a);
        if (a[0] && !payForm.account_id) setPayForm((f) => ({ ...f, account_id: a[0].id }));
      } finally {
        if (alive) setLoading(false);
      }
    }
    load();
    return () => { alive = false; };
  }, [activeBusinessId, refreshTick]);

  const curr = activeBusiness?.currency || "KES";
  const totalOwed = customers.reduce((s, c) => s + c.outstanding_balance_minor, 0);
  const totalOverdue = customers.reduce((s, c) => s + c.overdue_balance_minor, 0);
  const debtorsCount = customers.filter((c) => c.outstanding_balance_minor > 0).length;

  async function handleAddCustomer(e) {
    e.preventDefault();
    try {
      await apiRequest(`/businesses/${activeBusinessId}/customers`, {
        method: "POST",
        body: {
          name: cForm.name,
          phone: cForm.phone,
          email: cForm.email,
          credit_limit_minor: parseMajorToMinor(cForm.credit_limit),
          notes: cForm.notes,
        },
      });
      setAddOpen(false);
      setCForm({ name: "", phone: "", email: "", credit_limit: "", notes: "" });
      triggerRefresh();
      showToast("Customer added to your credit book.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleRecordPayment(e) {
    e.preventDefault();
    if (!payTarget) return;
    try {
      await apiRequest(`/businesses/${activeBusinessId}/customer-payments`, {
        method: "POST",
        body: {
          customer_id: payTarget.id,
          amount_minor: parseMajorToMinor(payForm.amount),
          account_id: payForm.account_id,
          payment_method: payForm.payment_method,
          mpesa_reference: payForm.mpesa_reference || null,
          notes: payForm.notes || `Repayment from ${payTarget.name}`,
        },
      });
      setPayTarget(null);
      setPayForm((f) => ({ ...f, amount: "", mpesa_reference: "", notes: "" }));
      triggerRefresh();
      showToast(`Repayment recorded for ${payTarget.name}.`);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

