"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Banknote, BellRing, FileText, HandCoins, MessageCircle, Pencil, Plus, Printer, Users } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney, parseMajorToMinor } from "@/lib/money";
import MetricCard from "@/components/ui/MetricCard";
import StatusBadge from "@/components/ui/StatusBadge";
import Modal from "@/components/ui/Modal";
import EmptyState from "@/components/ui/EmptyState";

export default function CustomersPage() {
  const { activeBusiness, activeBusinessId, lang, openQuickRecord, refreshTick, triggerRefresh, showToast } = useApp();
  const [customers, setCustomers] = useState([]);
  const [accounts, setAccounts] = useState([]);
  const [scoreMap, setScoreMap] = useState({});
  const [waPreview, setWaPreview] = useState(null);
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
        const [c, a, st] = await Promise.all([
          apiRequest(`/businesses/${activeBusinessId}/customers`),
          apiRequest(`/businesses/${activeBusinessId}/accounts?payment_only=true`),
          apiRequest(`/businesses/${activeBusinessId}/intelligence/story?language=${lang}`).catch(() => null),
        ]);
        if (!alive) return;
        setCustomers(c);
        setAccounts(a);
        const sMap = {};
        for (const item of st?.customer_scores || []) {
          sMap[item.customer_id] = item;
        }
        setScoreMap(sMap);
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

  async function handleWhatsAppReminder(cust) {
    try {
      const res = await apiRequest(
        `/businesses/${activeBusinessId}/customers/${cust.id}/whatsapp-reminder?language=${lang}`
      );
      setWaPreview(res);
    } catch (err) {
      showToast(err.message || "Could not prepare WhatsApp reminder", "error");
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
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-bold text-ink">{c.name}</span>
                        {scoreMap[c.id] && (
                          <span
                            title={scoreMap[c.id].summary}
                            className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                              scoreMap[c.id].tier === "reliable"
                                ? "bg-emerald-100 text-emerald-800"
                                : scoreMap[c.id].tier === "watch"
                                ? "bg-amber-100 text-amber-800"
                                : "bg-red-100 text-red-800"
                            }`}
                          >
                            Score {scoreMap[c.id].score}/100
                          </span>
                        )}
                      </div>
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
                          <>
                            <button
                              type="button"
                              onClick={() => handleWhatsAppReminder(c)}
                              className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 text-xs font-bold text-emerald-800 hover:bg-emerald-100"
                              title="Send 1-tap WhatsApp payment reminder"
                            >
                              <MessageCircle className="h-3.5 w-3.5" /> WhatsApp
                            </button>
                            <button
                              type="button"
                              onClick={() => handleSendReminder(c)}
                              className="inline-flex items-center gap-1 rounded-lg border border-stone-200 px-2.5 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-50"
                              title="Log & queue SMS payment reminder"
                            >
                              <BellRing className="h-3.5 w-3.5" /> SMS
                            </button>
                          </>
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

      {/* Add Customer Modal */}
      <Modal
        open={Boolean(waPreview)}
        onClose={() => setWaPreview(null)}
        title={`WhatsApp Reminder · ${waPreview?.customer_name || ""}`}
        subtitle="Polite payment reminder automatically populated with balance, overdue amount, and your M-Pesa Till."
      >
        {waPreview && (
          <div className="space-y-4">
            <pre className="whitespace-pre-wrap rounded-xl border border-stone-200 bg-paper p-3.5 font-sans text-xs leading-relaxed text-ink">
              {waPreview.message}
            </pre>
            <div className="flex flex-wrap justify-end gap-2">
              <button type="button" onClick={() => setWaPreview(null)} className="btn-secondary text-xs">
                Close
              </button>
              <a
                href={waPreview.whatsapp_url}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-primary text-xs"
              >
                <MessageCircle className="h-4 w-4" />
                Open in WhatsApp
              </a>
            </div>
          </div>
        )}
      </Modal>

      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Add Customer">
        <form onSubmit={handleAddCustomer} className="space-y-4">
          <div>
            <label className="label-text">Customer Full Name</label>
            <input required type="text" value={cForm.name} onChange={(e) => setCForm({ ...cForm, name: e.target.value })} placeholder="e.g. Jane Muthoni" className="input-field" />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Phone Number</label>
              <input type="text" value={cForm.phone} onChange={(e) => setCForm({ ...cForm, phone: e.target.value })} placeholder="+254 7..." className="input-field" />
            </div>
            <div>
              <label className="label-text">Credit Limit ({curr}, optional)</label>
              <input type="number" min="0" value={cForm.credit_limit} onChange={(e) => setCForm({ ...cForm, credit_limit: e.target.value })} placeholder="e.g. 5000" className="input-field tabular-nums" />
            </div>
          </div>
          <div>
            <label className="label-text">Notes (optional)</label>
            <input type="text" value={cForm.notes} onChange={(e) => setCForm({ ...cForm, notes: e.target.value })} placeholder="e.g. Apartment 3A, pays every Friday" className="input-field" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setAddOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Customer</button>
          </div>
        </form>
      </Modal>

      {/* Record Repayment Modal */}
      <Modal
        open={!!payTarget}
        onClose={() => setPayTarget(null)}
        title={payTarget ? `Record Repayment — ${payTarget.name}` : "Record Repayment"}
        subtitle={payTarget ? `Current balance owed: ${formatMoney(payTarget.outstanding_balance_minor, curr)} (supports partial or full repayment)` : ""}
      >
        <form onSubmit={handleRecordPayment} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Amount Received ({curr})</label>
              <input required type="number" step="0.01" min="1" value={payForm.amount} onChange={(e) => setPayForm({ ...payForm, amount: e.target.value })} className="input-field text-lg font-bold tabular-nums" />
            </div>
            <div>
              <label className="label-text">Payment Method</label>
              <select value={payForm.payment_method} onChange={(e) => setPayForm({ ...payForm, payment_method: e.target.value })} className="input-field">
                <option value="cash">Cash</option>
                <option value="mpesa">M-Pesa</option>
                <option value="bank">Bank</option>
              </select>
            </div>
          </div>
          <div>
            <label className="label-text">Deposit Into Account</label>
            <select value={payForm.account_id} onChange={(e) => setPayForm({ ...payForm, account_id: e.target.value })} className="input-field">
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>{a.name}</option>
              ))}
            </select>
          </div>
          {payForm.payment_method === "mpesa" && (
            <div>
              <label className="label-text">M-Pesa Reference (optional)</label>
              <input type="text" value={payForm.mpesa_reference} onChange={(e) => setPayForm({ ...payForm, mpesa_reference: e.target.value })} placeholder="e.g. SJQ11A2B3C" className="input-field uppercase" />
            </div>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setPayTarget(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Confirm Repayment</button>
          </div>
        </form>
      </Modal>

      {/* Customer Statement Modal */}
      <Modal
        open={!!statement}
        onClose={() => setStatement(null)}
        title={statement ? `Customer Statement — ${statement.customer.name}` : "Statement"}
        subtitle={statement ? `${statement.business_name} · Generated ${statement.generated_at.slice(0, 10)}` : ""}
        maxWidth="max-w-2xl"
      >
        {statement && (
          <div className="space-y-5">
            <div className="grid grid-cols-3 gap-3 rounded-2xl bg-paper p-4 text-center">
              <div>
                <div className="text-[11px] text-stone-500">Total Credit</div>
                <div className="mt-0.5 text-sm font-bold tabular-nums">{formatMoney(statement.customer.total_credit_minor, curr)}</div>
              </div>
              <div>
                <div className="text-[11px] text-stone-500">Total Repaid</div>
                <div className="mt-0.5 text-sm font-bold text-emerald-700 tabular-nums">{formatMoney(statement.customer.total_repaid_minor, curr)}</div>
              </div>
              <div>
                <div className="text-[11px] text-stone-500">Balance Due</div>
                <div className="mt-0.5 text-sm font-extrabold text-red-700 tabular-nums">{formatMoney(statement.customer.outstanding_balance_minor, curr)}</div>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-stone-200 uppercase text-stone-500">
                  <tr>
                    <th className="pb-2">Date</th>
                    <th className="pb-2">Description</th>
                    <th className="pb-2 text-right">Credit</th>
                    <th className="pb-2 text-right">Paid</th>
                    <th className="pb-2 text-right">Running Bal</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {statement.statement_lines.map((ln, i) => (
                    <tr key={i}>
                      <td className="py-2">{ln.date}</td>
                      <td className="py-2">
                        <div className="font-semibold text-ink">{ln.description}</div>
                        {ln.dispute_note && <div className="text-red-700">Dispute: {ln.dispute_note}</div>}
                        {ln.credit_sale_id && ln.status !== "paid" && (
                          <button
                            type="button"
                            onClick={() => { setDisputeTarget({ id: ln.credit_sale_id }); setDisputeNote(ln.dispute_note || ""); }}
                            className="text-[11px] font-semibold text-amber-800 underline"
                          >
                            Add / Edit Dispute Note
                          </button>
                        )}
                      </td>
                      <td className="py-2 text-right tabular-nums">{ln.charge_minor ? formatMoney(ln.charge_minor, curr) : "-"}</td>
                      <td className="py-2 text-right text-emerald-700 tabular-nums">{ln.payment_minor ? formatMoney(ln.payment_minor, curr) : "-"}</td>
                      <td className="py-2 text-right font-bold tabular-nums">{formatMoney(ln.running_balance_minor, curr)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => window.print()} className="btn-secondary">
                <Printer className="h-4 w-4" /> Print Statement
              </button>
              <button type="button" onClick={() => setStatement(null)} className="btn-primary">Done</button>
            </div>
          </div>
        )}
      </Modal>

      {/* Dispute Note Modal */}
      <Modal open={!!disputeTarget} onClose={() => setDisputeTarget(null)} title="Record Customer Dispute Note">
        <form onSubmit={handleSaveDispute} className="space-y-4">
          <div>
            <label className="label-text">Dispute Details</label>
            <textarea required rows={3} value={disputeNote} onChange={(e) => setDisputeNote(e.target.value)} placeholder="e.g. Customer says 1 item was returned damaged..." className="input-field" />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setDisputeTarget(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Note</button>
          </div>
        </form>
      </Modal>

      {/* Edit Customer Modal */}
      <Modal
        open={!!editTarget}
        onClose={() => setEditTarget(null)}
        title={editTarget ? `Edit Customer — ${editTarget.name}` : "Edit Customer"}
      >
        <form onSubmit={handleUpdateCustomer} className="space-y-4">
          <div>
            <label className="label-text">Customer Full Name</label>
            <input required type="text" value={editForm.name} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} className="input-field" />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Phone Number</label>
              <input type="text" value={editForm.phone} onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })} className="input-field" />
            </div>
            <div>
              <label className="label-text">Credit Limit ({curr})</label>
              <input type="number" min="0" value={editForm.credit_limit} onChange={(e) => setEditForm({ ...editForm, credit_limit: e.target.value })} placeholder="0 = No cap" className="input-field tabular-nums" />
            </div>
          </div>
          <div>
            <label className="label-text">Notes</label>
            <input type="text" value={editForm.notes} onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })} className="input-field" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setEditTarget(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Changes</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
