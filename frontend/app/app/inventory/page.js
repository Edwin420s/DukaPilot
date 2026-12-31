"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, ArrowUpDown, Clock, Package, Pencil, Plus } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney, parseMajorToMinor } from "@/lib/money";
import MetricCard from "@/components/ui/MetricCard";
import StatusBadge from "@/components/ui/StatusBadge";
import Modal from "@/components/ui/Modal";
import EmptyState from "@/components/ui/EmptyState";

export default function InventoryPage() {
  const { activeBusiness, activeBusinessId, refreshTick, triggerRefresh, showToast } = useApp();
  const [summary, setSummary] = useState(null);
  const [movements, setMovements] = useState([]);
  const [tab, setTab] = useState("all"); // all | low | slow | movements
  const [loading, setLoading] = useState(true);

  const [addOpen, setAddOpen] = useState(false);
  const [pForm, setPForm] = useState({
    name: "", sku: "", barcode: "", category: "General", unit: "pcs",
    purchase_cost: "", selling_price: "", quantity: "0", low_stock_threshold: "5",
  });

  const [mvTarget, setMvTarget] = useState(null);
  const [mvForm, setMvForm] = useState({ movement_type: "purchase", quantity: "10", unit_cost: "", notes: "" });

  const [editTarget, setEditTarget] = useState(null);
  const [editForm, setEditForm] = useState({
    name: "", sku: "", barcode: "", category: "", unit: "",
    purchase_cost: "", selling_price: "", low_stock_threshold: "5",
  });

  useEffect(() => {
    if (!activeBusinessId) return;
    let alive = true;
    async function load() {
      setLoading(true);
      try {
        const [s, m] = await Promise.all([
          apiRequest(`/businesses/${activeBusinessId}/inventory/summary`),
          apiRequest(`/businesses/${activeBusinessId}/stock-movements`),
        ]);
        if (!alive) return;
        setSummary(s);
        setMovements(m);
      } finally {
        if (alive) setLoading(false);
      }
    }
    load();
    return () => { alive = false; };
  }, [activeBusinessId, refreshTick]);

  const curr = activeBusiness?.currency || "KES";
  const allProducts = summary?.products || [];
  const visibleProducts =
    tab === "low" ? summary?.low_stock_items || [] : tab === "slow" ? summary?.slow_moving_items || [] : allProducts;

  async function handleAddProduct(e) {
    e.preventDefault();
    try {
      await apiRequest(`/businesses/${activeBusinessId}/products`, {
        method: "POST",
        body: {
          name: pForm.name,
          sku: pForm.sku,
          barcode: pForm.barcode,
          category: pForm.category,
          unit: pForm.unit,
          purchase_cost_minor: parseMajorToMinor(pForm.purchase_cost),
          selling_price_minor: parseMajorToMinor(pForm.selling_price),
          quantity_on_hand: parseInt(pForm.quantity || "0", 10) || 0,
          low_stock_threshold: parseInt(pForm.low_stock_threshold || "5", 10) || 5,
        },
      });
      setAddOpen(false);
      setPForm({ name: "", sku: "", barcode: "", category: "General", unit: "pcs", purchase_cost: "", selling_price: "", quantity: "0", low_stock_threshold: "5" });
      triggerRefresh();
      showToast("Product added to your shop inventory.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleRecordMovement(e) {
    e.preventDefault();
    if (!mvTarget) return;
    try {
      await apiRequest(`/businesses/${activeBusinessId}/stock-movements`, {
        method: "POST",
        body: {
          product_id: mvTarget.id,
          movement_type: mvForm.movement_type,
          quantity: parseInt(mvForm.quantity, 10),
          unit_cost_minor: mvForm.unit_cost ? parseMajorToMinor(mvForm.unit_cost) : null,
          notes: mvForm.notes,
        },
      });
      setMvTarget(null);
      triggerRefresh();
      showToast(`Stock updated for ${mvTarget.name}.`);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function openEditProduct(p) {
    setEditTarget(p);
    setEditForm({
      name: p.name || "",
      sku: p.sku || "",
      barcode: p.barcode || "",
      category: p.category || "General",
      unit: p.unit || "pcs",
      purchase_cost: String((p.purchase_cost_minor || 0) / 100),
      selling_price: String((p.selling_price_minor || 0) / 100),
      low_stock_threshold: String(p.low_stock_threshold ?? 5),
    });
  }

  async function handleUpdateProduct(e) {
    e.preventDefault();
    if (!editTarget) return;
    try {
      await apiRequest(`/businesses/${activeBusinessId}/products/${editTarget.id}`, {
        method: "PATCH",
        body: {
          name: editForm.name,
          sku: editForm.sku,
          barcode: editForm.barcode,
          category: editForm.category,
          unit: editForm.unit,
          purchase_cost_minor: parseMajorToMinor(editForm.purchase_cost),
          selling_price_minor: parseMajorToMinor(editForm.selling_price),
          low_stock_threshold: parseInt(editForm.low_stock_threshold || "5", 10) || 0,
        },
      });
      setEditTarget(null);
      triggerRefresh();
      showToast("Product details updated.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleArchiveProduct(p) {
    try {
      await apiRequest(`/businesses/${activeBusinessId}/products/${p.id}`, {
        method: "PATCH",
        body: { is_active: false },
      });
      setEditTarget(null);
      triggerRefresh();
      showToast(`Archived ${p.name} from active catalogue.`);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-ink">Inventory &amp; Stock</h1>
          <p className="text-sm text-stone-500">
            Weighted-average stock valuation, profit margins per item, low-stock alerts, and slow-moving capital detection.
          </p>
        </div>
        <button type="button" onClick={() => setAddOpen(true)} className="btn-primary">
          <Plus className="h-4 w-4" /> Add Product
        </button>
      </div>

      {summary && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCard title="Stock Cost Value" value={formatMoney(summary.total_cost_value_minor, curr)} subtitle={`${summary.total_units} units across ${summary.product_count} items`} icon={Package} />
          <MetricCard title="Potential Retail Value" value={formatMoney(summary.total_retail_value_minor, curr)} subtitle={`Potential profit: ${formatMoney(summary.potential_gross_profit_minor, curr)}`} icon={ArrowUpDown} tone="sage" />
          <MetricCard title="Low-Stock Items" value={String(summary.low_stock_count)} subtitle="At or below reorder level" icon={AlertTriangle} tone={summary.low_stock_count > 0 ? "warm" : "default"} />
          <MetricCard title="Tied Up in Slow Stock" value={formatMoney(summary.slow_moving_capital_minor, curr)} subtitle={`${summary.slow_moving_count} item(s) with zero sales in 14d`} icon={Clock} />
        </div>
      )}

