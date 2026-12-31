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

  async function openStatement(custId) {
    try {
      const st = await apiRequest(`/businesses/${activeBusinessId}/customers/${custId}/statement`);
      setStatement(st);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleSendReminder(cust) {
    try {
      const res = await apiRequest(`/businesses/${activeBusinessId}/customers/${cust.id}/remind`, {
        method: "POST",
        body: { channel: "sms" },
      });
      showToast(`Reminder logged for ${cust.name}: "${res.message_preview.slice(0, 70)}..."`);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleSaveDispute(e) {
    e.preventDefault();
    if (!disputeTarget) return;
    try {
      await apiRequest(`/businesses/${activeBusinessId}/credit-sales/${disputeTarget.id}/dispute`, {
        method: "PATCH",
        body: { dispute_note: disputeNote, status: "disputed" },
      });
      setDisputeTarget(null);
      setDisputeNote("");
      if (statement) await openStatement(statement.customer.id);
      triggerRefresh();
      showToast("Dispute note saved on credit record.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function openEditCustomer(c) {
    setEditTarget(c);
    setEditForm({
      name: c.name || "",
      phone: c.phone || "",
      email: c.email || "",
      credit_limit: c.credit_limit_minor ? String(c.credit_limit_minor / 100) : "",
      notes: c.notes || "",
    });
  }

  async function handleUpdateCustomer(e) {
    e.preventDefault();
    if (!editTarget) return;
    try {
      await apiRequest(`/businesses/${activeBusinessId}/customers/${editTarget.id}`, {
        method: "PATCH",
        body: {
          name: editForm.name,
          phone: editForm.phone,
          email: editForm.email,
          credit_limit_minor: parseMajorToMinor(editForm.credit_limit),
          notes: editForm.notes,
        },
      });
      setEditTarget(null);
      triggerRefresh();
      showToast("Customer profile updated.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-ink">Customers &amp; Credit Book</h1>
          <p className="text-sm text-stone-500">
            Every customer balance is calculated automatically from credit sales and repayments — never manually guessed.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => openQuickRecord("credit_sale")} className="btn-secondary">
            <HandCoins className="h-4 w-4" /> Record Credit Sale
          </button>
          <button type="button" onClick={() => setAddOpen(true)} className="btn-primary">
            <Plus className="h-4 w-4" /> Add Customer
          </button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <MetricCard title="Total Owed to You" value={formatMoney(totalOwed, curr)} subtitle={`${debtorsCount} customer(s) with open balance`} icon={HandCoins} />
        <MetricCard
          title="Overdue Credit"
          value={formatMoney(totalOverdue, curr)}
          subtitle="Not counted as cash available for restocking"
          icon={AlertCircle}
          tone={totalOverdue > 0 ? "danger" : "sage"}
        />
        <MetricCard title="Registered Customers" value={String(customers.length)} subtitle="With credit limits & full statements" icon={Users} />
      </div>

      {customers.length === 0 && !loading ? (
        <EmptyState
          icon={Users}
          title="No credit customers added yet"
          description="Add your regular credit customers to track what they owe, record partial repayments, and send friendly reminders."
          actionLabel="Add First Customer"
          onAction={() => setAddOpen(true)}
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-stone-200 bg-paper text-xs uppercase text-stone-500">
                <tr>
                  <th className="px-5 py-3">Customer</th>
                  <th className="px-5 py-3 text-right">Balance Owed</th>
                  <th className="px-5 py-3 text-right">Overdue</th>
                  <th className="px-5 py-3 text-right">Credit Limit</th>
                  <th className="px-5 py-3">Next Due</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {customers.map((c) => (
                  <tr key={c.id} className="hover:bg-stone-50/70">
                    <td className="px-5 py-3.5">
                      <div className="font-bold text-ink">{c.name}</div>
                      <div className="text-xs text-stone-500">{c.phone || "No phone"} {c.notes ? `· ${c.notes}` : ""}</div>
                    </td>
                    <td className="px-5 py-3.5 text-right font-extrabold text-ink tabular-nums">
                      {formatMoney(c.outstanding_balance_minor, curr)}
                    </td>
                    <td className="px-5 py-3.5 text-right tabular-nums">
                      {c.overdue_balance_minor > 0 ? (
                        <span className="font-bold text-red-700">{formatMoney(c.overdue_balance_minor, curr)}</span>
                      ) : (
                        <StatusBadge status="healthy" label="On Time" />
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-right text-xs text-stone-600 tabular-nums">
                      {c.credit_limit_minor > 0 ? formatMoney(c.credit_limit_minor, curr) : "No cap"}
                    </td>
                    <td className="px-5 py-3.5 text-xs text-stone-600">{c.next_due_date || "Settled"}</td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex flex-wrap justify-end gap-1.5">
                        {c.outstanding_balance_minor > 0 && (
                          <button
                            type="button"
                            onClick={() => {
                              setPayTarget(c);
                              setPayForm((f) => ({ ...f, amount: String(c.outstanding_balance_minor / 100) }));
                            }}
                            className="inline-flex items-center gap-1 rounded-lg bg-forest-soft px-2.5 py-1.5 text-xs font-bold text-forest hover:bg-forest hover:text-white transition"
                          >
                            <Banknote className="h-3.5 w-3.5" /> Record Payment
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => openEditCustomer(c)}
                          className="inline-flex items-center gap-1 rounded-lg border border-stone-200 px-2.5 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100"
                          title="Edit Customer Details"
                        >
                          <Pencil className="h-3.5 w-3.5" /> Edit
                        </button>
                        <button
                          type="button"
                          onClick={() => openStatement(c.id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-stone-200 px-2.5 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100"
                        >
                          <FileText className="h-3.5 w-3.5" /> Statement
                        </button>
                        {c.outstanding_balance_minor > 0 && (
                          <button
                            type="button"
                            onClick={() => handleSendReminder(c)}
                            className="inline-flex items-center gap-1 rounded-lg border border-stone-200 px-2.5 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-50"
                            title="Send friendly payment reminder"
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

