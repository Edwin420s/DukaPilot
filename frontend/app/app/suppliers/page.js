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

      <div className="grid gap-4 sm:grid-cols-3">
        <MetricCard title="Total Owed to Suppliers" value={formatMoney(totalPayable, curr)} subtitle="Deducted from your restock budget when due soon" icon={Truck} />
        <MetricCard title="Overdue Supplier Bills" value={formatMoney(totalOverdue, curr)} subtitle="Prioritize settling overdue invoices" icon={Banknote} tone={totalOverdue > 0 ? "danger" : "sage"} />
        <MetricCard title="Wholesalers & Suppliers" value={String(suppliers.length)} subtitle="Price history tracked per product" icon={Scale} />
      </div>

      {suppliers.length === 0 && !loading ? (
        <EmptyState
          icon={Truck}
          title="No suppliers added yet"
          description="Add your wholesalers and distributors to track invoices, due dates, and compare purchase prices."
          actionLabel="Add First Supplier"
          onAction={() => setAddOpen(true)}
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-stone-200 bg-paper text-xs uppercase text-stone-500">
                <tr>
                  <th className="px-5 py-3">Supplier</th>
                  <th className="px-5 py-3 text-right">Total Billed</th>
                  <th className="px-5 py-3 text-right">Balance Owed</th>
                  <th className="px-5 py-3">Next Due Date</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {suppliers.map((s) => (
                  <tr key={s.id} className="hover:bg-stone-50/70">
                    <td className="px-5 py-3.5">
                      <div className="font-bold text-ink">{s.name}</div>
                      <div className="text-xs text-stone-500">{s.category} · {s.phone || "No phone"}</div>
                    </td>
                    <td className="px-5 py-3.5 text-right tabular-nums text-stone-600">{formatMoney(s.total_billed_minor, curr)}</td>
                    <td className="px-5 py-3.5 text-right font-extrabold tabular-nums">
                      <span className={s.is_overdue ? "text-red-700" : "text-ink"}>{formatMoney(s.outstanding_payable_minor, curr)}</span>
                    </td>
                    <td className="px-5 py-3.5 text-xs">
                      {s.is_overdue ? <StatusBadge status="overdue" label={`Overdue (${s.next_due_date})`} /> : s.next_due_date || "Settled"}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex gap-1.5">
                        {s.outstanding_payable_minor > 0 && (
                          <button
                            type="button"
                            onClick={() => {
                              setPayTarget(s);
                              setPayForm((f) => ({ ...f, amount: String(s.outstanding_payable_minor / 100) }));
                            }}
                            className="inline-flex items-center gap-1 rounded-lg bg-forest-soft px-2.5 py-1.5 text-xs font-bold text-forest hover:bg-forest hover:text-white transition"
                          >
                            <Banknote className="h-3.5 w-3.5" /> Pay Supplier
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => openStatement(s.id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-stone-200 px-2.5 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100"
                        >
                          <FileText className="h-3.5 w-3.5" /> Statement
                        </button>
                        {s.outstanding_payable_minor > 0 && (
                          <button
                            type="button"
                            onClick={() => handleRemindSupplier(s)}
                            className="inline-flex items-center gap-1 rounded-lg border border-stone-200 px-2.5 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-50"
                            title="Schedule supplier payment reminder"
                          >
                            <BellRing className="h-3.5 w-3.5" /> Remind
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Supplier Price Comparisons */}
      {comparisons.length > 0 && (
        <div className="card p-6">
          <div className="flex items-center gap-2">
            <Scale className="h-4 w-4 text-forest" />
            <h2 className="text-base font-bold text-ink">Supplier Wholesale Price Comparison</h2>
          </div>
          <p className="mt-0.5 text-xs text-stone-500">
            Automatically built from your recorded stock purchases so you buy from the best-value wholesaler.
          </p>
          <div className="mt-4 space-y-3">
            {comparisons.map((cmp) => (
              <div key={cmp.product_id} className="rounded-2xl border border-stone-200 bg-paper p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-bold text-ink">{cmp.product_name}</div>
                  <div className="text-xs font-bold text-forest">
                    Best Price: {formatMoney(cmp.best_unit_cost_minor, curr)} ({cmp.best_supplier_name})
                    {cmp.potential_unit_saving_minor > 0 && (
                      <span className="ml-2 rounded-full bg-emerald-100 px-2 py-0.5 text-emerald-800">
                        Save {formatMoney(cmp.potential_unit_saving_minor, curr)} / unit
                      </span>
                    )}
                  </div>
                </div>
                <div className="mt-2.5 flex flex-wrap gap-2">
                  {cmp.suppliers.map((sup) => (
                    <div key={sup.supplier_id} className="rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs">
                      <span className="font-semibold text-ink">{sup.supplier_name}:</span>{" "}
                      <span className="font-bold tabular-nums">{formatMoney(sup.latest_unit_cost_minor, curr)}</span>
                      <span className="ml-1 text-stone-400">({sup.last_purchase_date})</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Add Supplier Modal */}
