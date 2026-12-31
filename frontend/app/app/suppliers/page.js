"use client";

import { useEffect, useState } from "react";
import { Banknote, BellRing, FilePlus2, FileText, PackagePlus, Plus, Scale, Truck } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney, parseMajorToMinor } from "@/lib/money";
import MetricCard from "@/components/ui/MetricCard";
import StatusBadge from "@/components/ui/StatusBadge";
import Modal from "@/components/ui/Modal";
import EmptyState from "@/components/ui/EmptyState";

export default function SuppliersPage() {
  const { activeBusiness, activeBusinessId, openQuickRecord, refreshTick, triggerRefresh, showToast } = useApp();
  const [suppliers, setSuppliers] = useState([]);
  const [comparisons, setComparisons] = useState([]);
  const [accounts, setAccounts] = useState([]);
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);

  const [addOpen, setAddOpen] = useState(false);
  const [sForm, setSForm] = useState({ name: "", phone: "", email: "", category: "General Wholesale", notes: "" });

  const [invOpen, setInvOpen] = useState(false);
  const [invForm, setInvForm] = useState({
    supplier_id: "",
    invoice_number: "",
    amount: "",
    due_date: new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10),
    product_id: "",
    quantity: "",
    notes: "",
  });

  const [payTarget, setPayTarget] = useState(null);
  const [payForm, setPayForm] = useState({ amount: "", account_id: "", payment_method: "mpesa", mpesa_reference: "", notes: "" });

  const [statement, setStatement] = useState(null);

  useEffect(() => {
    if (!activeBusinessId) return;
    let alive = true;
    async function load() {
      setLoading(true);
      try {
        const [s, cmp, a, p] = await Promise.all([
          apiRequest(`/businesses/${activeBusinessId}/suppliers`),
          apiRequest(`/businesses/${activeBusinessId}/suppliers/price-comparisons`),
          apiRequest(`/businesses/${activeBusinessId}/accounts?payment_only=true`),
          apiRequest(`/businesses/${activeBusinessId}/products`).catch(() => []),
        ]);
        if (!alive) return;
        setSuppliers(s);
        setComparisons(cmp);
        setAccounts(a);
        setProducts(p);
        if (a[0] && !payForm.account_id) setPayForm((f) => ({ ...f, account_id: a[0].id }));
        if (s[0] && !invForm.supplier_id) setInvForm((f) => ({ ...f, supplier_id: s[0].id }));
      } finally {
        if (alive) setLoading(false);
      }
    }
    load();
    return () => { alive = false; };
  }, [activeBusinessId, refreshTick]);

  const curr = activeBusiness?.currency || "KES";
  const totalPayable = suppliers.reduce((s, x) => s + x.outstanding_payable_minor, 0);
  const totalOverdue = suppliers.reduce((s, x) => s + x.overdue_payable_minor, 0);

  async function handleAddSupplier(e) {
    e.preventDefault();
    try {
      await apiRequest(`/businesses/${activeBusinessId}/suppliers`, { method: "POST", body: sForm });
      setAddOpen(false);
      setSForm({ name: "", phone: "", email: "", category: "General Wholesale", notes: "" });
      triggerRefresh();
      showToast("Supplier saved.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handlePaySupplier(e) {
    e.preventDefault();
    if (!payTarget) return;
    try {
      await apiRequest(`/businesses/${activeBusinessId}/supplier-payments`, {
        method: "POST",
        body: {
          supplier_id: payTarget.id,
          amount_minor: parseMajorToMinor(payForm.amount),
          account_id: payForm.account_id,
          payment_method: payForm.payment_method,
          mpesa_reference: payForm.mpesa_reference || null,
          notes: payForm.notes || `Payment to ${payTarget.name}`,
        },
      });
      setPayTarget(null);
      setPayForm((f) => ({ ...f, amount: "", mpesa_reference: "", notes: "" }));
      triggerRefresh();
      showToast(`Recorded supplier payment to ${payTarget.name}.`);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function openStatement(sid) {
    try {
      const st = await apiRequest(`/businesses/${activeBusinessId}/suppliers/${sid}/statement`);
      setStatement(st);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleRecordInvoice(e) {
    e.preventDefault();
    try {
      await apiRequest(`/businesses/${activeBusinessId}/supplier-invoices`, {
        method: "POST",
        body: {
          supplier_id: invForm.supplier_id,
          invoice_number: invForm.invoice_number,
          amount_minor: parseMajorToMinor(invForm.amount),
          due_date: invForm.due_date,
          product_id: invForm.product_id || null,
          quantity: invForm.quantity ? parseInt(invForm.quantity, 10) : null,
          notes: invForm.notes,
        },
      });
      setInvOpen(false);
      setInvForm((f) => ({ ...f, invoice_number: "", amount: "", product_id: "", quantity: "", notes: "" }));
      triggerRefresh();
      showToast("Supplier invoice recorded in payables ledger.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleRemindSupplier(sup) {
    try {
      const res = await apiRequest(`/businesses/${activeBusinessId}/suppliers/${sup.id}/remind`, {
        method: "POST",
        body: { channel: "in_app" },
      });
      showToast(`Payment reminder scheduled for ${sup.name}: "${res.message_preview.slice(0, 65)}..."`);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-ink">Suppliers &amp; Stock Purchases</h1>
          <p className="text-sm text-stone-500">
            Track supplier bills, record partial payments, and compare wholesale unit prices before reordering.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => openQuickRecord("stock_purchase")} className="btn-secondary">
            <PackagePlus className="h-4 w-4" /> Record Stock Purchase
          </button>
          {suppliers.length > 0 && (
            <button type="button" onClick={() => setInvOpen(true)} className="btn-secondary">
              <FilePlus2 className="h-4 w-4" /> Record Supplier Invoice
            </button>
          )}
          <button type="button" onClick={() => setAddOpen(true)} className="btn-primary">
            <Plus className="h-4 w-4" /> Add Supplier
          </button>
        </div>
      </div>

