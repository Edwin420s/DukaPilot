"use client";

import { useEffect, useState } from "react";
import { Plus, Receipt, Split, Tag, UserMinus } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney } from "@/lib/money";
import MetricCard from "@/components/ui/MetricCard";
import Modal from "@/components/ui/Modal";

export default function ExpensesPage() {
  const { activeBusiness, activeBusinessId, openQuickRecord, refreshTick, triggerRefresh, showToast } = useApp();
  const [data, setData] = useState(null);
  const [categories, setCategories] = useState([]);
  const [catModal, setCatModal] = useState(false);
  const [newCatName, setNewCatName] = useState("");

  useEffect(() => {
    if (!activeBusinessId) return;
    let alive = true;
    async function load() {
      const [exp, cats] = await Promise.all([
        apiRequest(`/businesses/${activeBusinessId}/expenses`),
        apiRequest(`/businesses/${activeBusinessId}/expense-categories`),
      ]);
      if (!alive) return;
      setData(exp);
      setCategories(cats);
    }
    load();
    return () => { alive = false; };
  }, [activeBusinessId, refreshTick]);

  const curr = activeBusiness?.currency || "KES";

  async function handleAddCategory(e) {
    e.preventDefault();
    try {
      await apiRequest(`/businesses/${activeBusinessId}/expense-categories`, {
        method: "POST",
        body: { name: newCatName },
      });
      setNewCatName("");
      setCatModal(false);
      triggerRefresh();
      showToast("Custom expense category added.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-ink">Shop Expenses vs. Personal Withdrawals</h1>
          <p className="text-sm text-stone-500">
            Keeping shop operating costs separate from personal/household money guarantees an honest view of your real business profit.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => setCatModal(true)} className="btn-secondary">
            <Tag className="h-4 w-4" /> Add Category
          </button>
          <button type="button" onClick={() => openQuickRecord("owner_withdrawal")} className="btn-secondary">
            <UserMinus className="h-4 w-4" /> Personal Withdrawal
          </button>
          <button type="button" onClick={() => openQuickRecord("expense")} className="btn-primary">
            <Plus className="h-4 w-4" /> Record Shop Expense
          </button>
        </div>
      </div>

      {/* Clear Side-by-Side Totals */}
      <div className="grid gap-4 sm:grid-cols-2">
        <MetricCard
          title="Shop Operating Expenses"
          value={formatMoney(data?.operating_expenses_total_minor || 0, curr)}
          subtitle="Rent, electricity, wages, transport, packaging — reduces shop profit"
          icon={Receipt}
        />
        <MetricCard
          title="Personal & Household Withdrawals"
          value={formatMoney(data?.personal_withdrawals_total_minor || 0, curr)}
          subtitle="Owner drawings taken for family/personal needs — kept separate from profit"
          icon={Split}
          tone="warm"
        />
      </div>

      {/* Expense Categories Pills */}
      <div className="card p-5">
        <div className="text-xs font-bold uppercase tracking-wider text-stone-500">Your Shop Expense Categories</div>
        <div className="mt-3 flex flex-wrap gap-2">
          {categories.map((c) => (
            <span key={c.id} className="rounded-full border border-stone-200 bg-paper px-3 py-1 text-xs font-semibold text-stone-700">
              {c.name}
            </span>
          ))}
        </div>
      </div>

      {/* Side-by-side lists */}
      <div className="grid gap-5 lg:grid-cols-2">
        <div className="card p-5">
          <h2 className="text-base font-bold text-ink">Recorded Shop Expenses</h2>
          <div className="mt-4 divide-y divide-stone-100">
            {(data?.expenses || []).length === 0 ? (
              <p className="py-6 text-center text-sm text-stone-500">No shop expenses recorded yet.</p>
            ) : (
              data.expenses.map((e) => (
                <div key={e.id} className="flex items-center justify-between py-3">
                  <div>
                    <div className="text-sm font-semibold text-ink">{e.description}</div>
                    <div className="text-xs text-stone-500">{e.tx_date} · {e.expense_category_name || "Operating Expense"} · {e.payment_method}</div>
                  </div>
                  <div className="font-bold text-ink tabular-nums">{formatMoney(e.amount_minor, curr)}</div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="card border-amber-200/80 p-5">
          <h2 className="text-base font-bold text-amber-950">Personal / Household Withdrawals</h2>
          <p className="text-xs text-amber-800">Tracked transparently as owner drawings so you always see how much cash left for home use.</p>
          <div className="mt-4 divide-y divide-stone-100">
            {(data?.personal_withdrawals || []).length === 0 ? (
              <p className="py-6 text-center text-sm text-stone-500">No personal withdrawals recorded yet.</p>
            ) : (
              data.personal_withdrawals.map((w) => (
                <div key={w.id} className="flex items-center justify-between py-3">
                  <div>
                    <div className="text-sm font-semibold text-ink">{w.description}</div>
                    <div className="text-xs text-stone-500">{w.tx_date} · From {w.account_name || w.payment_method}</div>
                  </div>
                  <div className="font-bold text-amber-900 tabular-nums">{formatMoney(w.amount_minor, curr)}</div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      <Modal open={catModal} onClose={() => setCatModal(false)} title="Add Custom Expense Category">
        <form onSubmit={handleAddCategory} className="space-y-4">
          <div>
            <label className="label-text">Category Name</label>
            <input required type="text" value={newCatName} onChange={(e) => setNewCatName(e.target.value)} placeholder="e.g. Security Guard, Cold Storage, Cleaning" className="input-field" />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setCatModal(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Create Category</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
