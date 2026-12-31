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

