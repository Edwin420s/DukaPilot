"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Banknote, BellRing, FilePlus2, FileText, MessageCircle, PackagePlus, Plus, Scale, Sparkles, Truck } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney, parseMajorToMinor } from "@/lib/money";
import MetricCard from "@/components/ui/MetricCard";
import StatusBadge from "@/components/ui/StatusBadge";
import Modal from "@/components/ui/Modal";
import EmptyState from "@/components/ui/EmptyState";

export default function SuppliersPage() {
  const { activeBusiness, activeBusinessId, lang, openQuickRecord, refreshTick, triggerRefresh, showToast } = useApp();
  const [suppliers, setSuppliers] = useState([]);
  const [comparisons, setComparisons] = useState([]);
  const [suggested, setSuggested] = useState(null);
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
        const [s, cmp, sug, a, p] = await Promise.all([
          apiRequest(`/businesses/${activeBusinessId}/suppliers`),
          apiRequest(`/businesses/${activeBusinessId}/suppliers/price-comparisons`),
          apiRequest(`/businesses/${activeBusinessId}/suppliers/suggested-orders?language=${lang}`).catch(() => null),
          apiRequest(`/businesses/${activeBusinessId}/accounts?payment_only=true`),
          apiRequest(`/businesses/${activeBusinessId}/products`).catch(() => []),
        ]);
        if (!alive) return;
        setSuppliers(s);
        setComparisons(cmp);
        setSuggested(sug);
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

      {/* Wholesale Price-Hike Alerts */}
      {suggested?.price_alerts?.length > 0 && (
        <div className="card border-amber-200 bg-amber-50/50 p-5">
          <div className="flex items-center gap-2 text-amber-900">
            <AlertTriangle className="h-4 w-4 text-amber-700" />
            <h2 className="text-base font-extrabold">Wholesale Price-Hike Alerts (≥ 5% Jump)</h2>
          </div>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            {suggested.price_alerts.map((al) => (
              <div key={al.product_id} className="rounded-xl border border-amber-200 bg-white p-3.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-extrabold text-ink">{al.product_name}</span>
                  <span className="rounded-full bg-red-100 px-2 py-0.5 font-bold text-red-700">
                    +{al.pct_increase}%
                  </span>
                </div>
                <div className="mt-1 text-stone-600">
                  Latest: <strong>{formatMoney(al.latest_cost_minor, curr)}/{al.unit}</strong> ({al.latest_supplier}) vs
                  prior avg {formatMoney(al.prior_avg_cost_minor, curr)}.
                </div>
                <div className="mt-1.5 font-semibold text-forest">{al.recommendation}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Smart ML Restock Orders (Ready for WhatsApp) */}
      {suggested?.orders?.length > 0 && (
        <div className="card p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-forest" />
                <h2 className="text-base font-extrabold text-ink">Smart Restock Orders (By Stockout Prediction)</h2>
              </div>
              <p className="mt-0.5 text-xs text-stone-500">
                Grouped automatically by your lowest-cost recorded supplier for each fast-selling or low-stock item.
              </p>
            </div>
            <div className="rounded-xl bg-paper px-3 py-1.5 text-xs font-bold text-ink tabular-nums">
              Safe Budget: {formatMoney(suggested.safe_to_spend_minor, curr)} · Total Est:{" "}
              <span className={suggested.all_fit_safe_budget ? "text-forest" : "text-amber-700"}>
                {formatMoney(suggested.total_suggested_order_minor, curr)}
              </span>
            </div>
          </div>

          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {suggested.orders.map((ord, idx) => (
              <div key={ord.supplier_id || idx} className="rounded-2xl border border-stone-200 bg-paper p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="font-extrabold text-ink">{ord.supplier_name}</div>
                    <div className="text-xs text-stone-500">
                      {ord.items_count} item(s) · Est.{" "}
                      <strong className="tabular-nums text-ink">{formatMoney(ord.estimated_total_minor, curr)}</strong>
                    </div>
                  </div>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                      ord.fits_safe_to_spend ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {ord.fits_safe_to_spend ? "Fits Safe Budget" : "Exceeds Safe Budget"}
                  </span>
                </div>
                <ul className="mt-3 space-y-1.5 text-xs text-stone-700">
                  {ord.items.map((ln) => (
                    <li key={ln.product_id} className="flex justify-between gap-2 rounded-lg bg-white px-2.5 py-1.5">
                      <span className="truncate font-medium">
                        {ln.product_name} ({ln.quantity_on_hand} left
                        {ln.predicted_days_left != null ? ` · ~${ln.predicted_days_left}d` : ""})
                      </span>
                      <span className="shrink-0 font-bold tabular-nums text-forest">
                        Order {ln.order_qty} {ln.unit}
                      </span>
                    </li>
                  ))}
                </ul>
                <div className="mt-3 flex justify-end">
                  <a
                    href={ord.whatsapp_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn-primary py-2 text-xs"
                  >
                    <MessageCircle className="h-3.5 w-3.5" />
                    Send Order on WhatsApp
                  </a>
                </div>
              </div>
            ))}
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
      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Add Supplier">
        <form onSubmit={handleAddSupplier} className="space-y-4">
          <div>
            <label className="label-text">Supplier / Wholesaler Name</label>
            <input required type="text" value={sForm.name} onChange={(e) => setSForm({ ...sForm, name: e.target.value })} placeholder="e.g. Eastleigh Wholesale Depot" className="input-field" />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Phone Number</label>
              <input type="text" value={sForm.phone} onChange={(e) => setSForm({ ...sForm, phone: e.target.value })} placeholder="+254 7..." className="input-field" />
            </div>
            <div>
              <label className="label-text">Category</label>
              <input type="text" value={sForm.category} onChange={(e) => setSForm({ ...sForm, category: e.target.value })} className="input-field" />
            </div>
          </div>
          <div>
            <label className="label-text">Notes</label>
            <input type="text" value={sForm.notes} onChange={(e) => setSForm({ ...sForm, notes: e.target.value })} placeholder="Delivery days, credit terms..." className="input-field" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setAddOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Supplier</button>
          </div>
        </form>
      </Modal>

      {/* Pay Supplier Modal */}
      <Modal
        open={!!payTarget}
        onClose={() => setPayTarget(null)}
        title={payTarget ? `Pay Supplier — ${payTarget.name}` : "Pay Supplier"}
        subtitle={payTarget ? `Current balance owed: ${formatMoney(payTarget.outstanding_payable_minor, curr)}` : ""}
      >
        <form onSubmit={handlePaySupplier} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Amount Paid ({curr})</label>
              <input required type="number" step="0.01" min="1" value={payForm.amount} onChange={(e) => setPayForm({ ...payForm, amount: e.target.value })} className="input-field text-lg font-bold tabular-nums" />
            </div>
            <div>
              <label className="label-text">Payment Method</label>
              <select value={payForm.payment_method} onChange={(e) => setPayForm({ ...payForm, payment_method: e.target.value })} className="input-field">
                <option value="mpesa">M-Pesa</option>
                <option value="cash">Cash</option>
                <option value="bank">Bank Transfer</option>
              </select>
            </div>
          </div>
          <div>
            <label className="label-text">Pay From Account</label>
            <select value={payForm.account_id} onChange={(e) => setPayForm({ ...payForm, account_id: e.target.value })} className="input-field">
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>{a.name} ({formatMoney(a.balance_minor, curr)})</option>
              ))}
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setPayTarget(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Confirm Payment</button>
          </div>
        </form>
      </Modal>

      {/* Supplier Statement Modal */}
      <Modal
        open={!!statement}
        onClose={() => setStatement(null)}
        title={statement ? `Supplier Statement — ${statement.supplier.name}` : "Statement"}
        maxWidth="max-w-2xl"
      >
        {statement && (
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-3 rounded-2xl bg-paper p-4 text-center">
              <div>
                <div className="text-[11px] text-stone-500">Total Billed</div>
                <div className="mt-0.5 text-sm font-bold tabular-nums">{formatMoney(statement.supplier.total_billed_minor, curr)}</div>
              </div>
              <div>
                <div className="text-[11px] text-stone-500">Total Paid</div>
                <div className="mt-0.5 text-sm font-bold text-emerald-700 tabular-nums">{formatMoney(statement.supplier.total_paid_minor, curr)}</div>
              </div>
              <div>
                <div className="text-[11px] text-stone-500">Remaining</div>
                <div className="mt-0.5 text-sm font-extrabold text-ink tabular-nums">{formatMoney(statement.supplier.outstanding_payable_minor, curr)}</div>
              </div>
            </div>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-stone-200 uppercase text-stone-500">
                <tr>
                  <th className="pb-2">Date</th>
                  <th className="pb-2">Ref / Details</th>
                  <th className="pb-2 text-right">Billed</th>
                  <th className="pb-2 text-right">Paid</th>
                  <th className="pb-2 text-right">Balance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {statement.statement_lines.map((ln, idx) => (
                  <tr key={idx}>
                    <td className="py-2">{ln.date}</td>
                    <td className="py-2 font-medium text-ink">{ln.reference} — {ln.description}</td>
                    <td className="py-2 text-right tabular-nums">{ln.billed_minor ? formatMoney(ln.billed_minor, curr) : "-"}</td>
                    <td className="py-2 text-right text-emerald-700 tabular-nums">{ln.paid_minor ? formatMoney(ln.paid_minor, curr) : "-"}</td>
                    <td className="py-2 text-right font-bold tabular-nums">{formatMoney(ln.running_balance_minor, curr)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Modal>

      {/* Record Supplier Invoice Modal */}
      <Modal
        open={invOpen}
        onClose={() => setInvOpen(false)}
        title="Record Supplier Invoice (Credit Bill)"
        subtitle="Logs an unpaid wholesaler bill into Accounts Payable and updates stock if a product is selected."
      >
        <form onSubmit={handleRecordInvoice} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Supplier</label>
              <select
                required
                value={invForm.supplier_id}
                onChange={(e) => setInvForm({ ...invForm, supplier_id: e.target.value })}
                className="input-field"
              >
                {suppliers.map((s) => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label-text">Invoice Number</label>
              <input
                required
                type="text"
                value={invForm.invoice_number}
                onChange={(e) => setInvForm({ ...invForm, invoice_number: e.target.value })}
                placeholder="e.g. INV-2026-904"
                className="input-field uppercase"
              />
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Invoice Total ({curr})</label>
              <input
                required
                type="number"
                step="0.01"
                min="1"
                value={invForm.amount}
                onChange={(e) => setInvForm({ ...invForm, amount: e.target.value })}
                className="input-field font-bold tabular-nums"
              />
            </div>
            <div>
              <label className="label-text">Payment Due Date</label>
              <input
                required
                type="date"
                value={invForm.due_date}
                onChange={(e) => setInvForm({ ...invForm, due_date: e.target.value })}
                className="input-field"
              />
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Stock Product (optional)</label>
              <select
                value={invForm.product_id}
                onChange={(e) => setInvForm({ ...invForm, product_id: e.target.value })}
                className="input-field"
              >
                <option value="">General stock / no single item</option>
                {products.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label-text">Units Delivered (if product chosen)</label>
              <input
                type="number"
                min="1"
                disabled={!invForm.product_id}
                value={invForm.quantity}
                onChange={(e) => setInvForm({ ...invForm, quantity: e.target.value })}
                placeholder="e.g. 20"
                className="input-field tabular-nums"
              />
            </div>
          </div>
          <div>
            <label className="label-text">Notes (optional)</label>
            <input
              type="text"
              value={invForm.notes}
              onChange={(e) => setInvForm({ ...invForm, notes: e.target.value })}
              placeholder="e.g. 7-day wholesale credit terms"
              className="input-field"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setInvOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Supplier Invoice</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
