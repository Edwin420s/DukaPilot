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

