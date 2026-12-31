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

      {/* Filter Tabs */}
      <div className="inline-flex flex-wrap rounded-xl border border-stone-200 bg-white p-1">
        {[
          { id: "all", label: `All Products (${allProducts.length})` },
          { id: "low", label: `Low Stock (${summary?.low_stock_count || 0})` },
          { id: "slow", label: `Slow Moving (${summary?.slow_moving_count || 0})` },
          { id: "movements", label: `Stock History (${movements.length})` },
        ].map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            className={`rounded-lg px-3.5 py-2 text-xs font-bold transition ${
              tab === item.id ? "bg-forest text-white" : "text-stone-600 hover:text-ink"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === "movements" ? (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-stone-200 bg-paper text-xs uppercase text-stone-500">
                <tr>
                  <th className="px-5 py-3">Date</th>
                  <th className="px-5 py-3">Product</th>
                  <th className="px-5 py-3">Movement</th>
                  <th className="px-5 py-3 text-right">Change</th>
                  <th className="px-5 py-3 text-right">Stock After</th>
                  <th className="px-5 py-3">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {movements.map((mv) => (
                  <tr key={mv.id}>
                    <td className="px-5 py-3 text-xs text-stone-500">{mv.movement_date}</td>
                    <td className="px-5 py-3 font-semibold text-ink">{mv.product_name}</td>
                    <td className="px-5 py-3 capitalize text-xs font-semibold text-stone-700">{mv.movement_type.replace("_", " ")}</td>
                    <td className={`px-5 py-3 text-right font-bold tabular-nums ${mv.quantity_delta >= 0 ? "text-emerald-700" : "text-red-700"}`}>
                      {mv.quantity_delta >= 0 ? `+${mv.quantity_delta}` : mv.quantity_delta}
                    </td>
                    <td className="px-5 py-3 text-right font-semibold tabular-nums">{mv.balance_after}</td>
                    <td className="px-5 py-3 text-xs text-stone-500">{mv.notes || "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : visibleProducts.length === 0 && !loading ? (
        <EmptyState
          icon={Package}
          title={tab === "all" ? "No products in your catalogue yet" : "No items match this filter"}
          description={tab === "all" ? "Add your top-selling items with buying cost and selling price to see true margins and stock valuation." : "Your stock looks clear under this category."}
          actionLabel={tab === "all" ? "Add First Product" : undefined}
          onAction={tab === "all" ? () => setAddOpen(true) : undefined}
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-stone-200 bg-paper text-xs uppercase text-stone-500">
                <tr>
                  <th className="px-5 py-3">Product</th>
                  <th className="px-5 py-3 text-right">Avg Cost</th>
                  <th className="px-5 py-3 text-right">Sell Price</th>
                  <th className="px-5 py-3 text-right">Margin</th>
                  <th className="px-5 py-3 text-right">On Hand</th>
                  <th className="px-5 py-3 text-right">Stock Value</th>
                  <th className="px-5 py-3">Health</th>
                  <th className="px-5 py-3 text-right">Adjust</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {visibleProducts.map((p) => (
                  <tr key={p.id} className="hover:bg-stone-50/70">
                    <td className="px-5 py-3.5">
                      <div className="font-bold text-ink">{p.name}</div>
                      <div className="text-xs text-stone-500">{p.category} {p.sku ? `· SKU ${p.sku}` : ""}</div>
                    </td>
                    <td className="px-5 py-3.5 text-right tabular-nums text-stone-600">{formatMoney(p.purchase_cost_minor, curr)}</td>
                    <td className="px-5 py-3.5 text-right font-semibold tabular-nums text-ink">{formatMoney(p.selling_price_minor, curr)}</td>
                    <td className="px-5 py-3.5 text-right text-xs font-bold text-forest tabular-nums">{p.margin_pct}%</td>
                    <td className="px-5 py-3.5 text-right font-extrabold tabular-nums">
                      {p.quantity_on_hand} <span className="text-xs font-normal text-stone-500">{p.unit}</span>
                    </td>
                    <td className="px-5 py-3.5 text-right font-semibold tabular-nums">{formatMoney(p.stock_value_minor, curr)}</td>
                    <td className="px-5 py-3.5">
                      {p.is_low_stock ? (
                        <StatusBadge status="low_stock" />
                      ) : p.is_slow_moving ? (
                        <StatusBadge status="slow_moving" />
                      ) : (
                        <StatusBadge status="healthy" />
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => openEditProduct(p)}
                          className="inline-flex items-center gap-1 rounded-lg border border-stone-200 px-2.5 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-100"
                          title="Edit Product Details"
                        >
                          <Pencil className="h-3.5 w-3.5" /> Edit
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setMvTarget(p);
                            setMvForm({
                              movement_type: "purchase",
                              quantity: "10",
                              unit_cost: String(p.purchase_cost_minor / 100),
                              notes: "",
                            });
                          }}
                          className="rounded-lg border border-stone-200 px-2.5 py-1.5 text-xs font-bold text-forest hover:bg-forest-soft"
                        >
                          Update Stock
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Add Product Modal */}
      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Add Product to Inventory">
        <form onSubmit={handleAddProduct} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Product Name</label>
              <input required type="text" value={pForm.name} onChange={(e) => setPForm({ ...pForm, name: e.target.value })} placeholder="e.g. Pembe Maize Flour 2kg" className="input-field" />
            </div>
            <div>
              <label className="label-text">Category</label>
              <input type="text" value={pForm.category} onChange={(e) => setPForm({ ...pForm, category: e.target.value })} className="input-field" />
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="label-text">SKU (optional)</label>
              <input type="text" value={pForm.sku} onChange={(e) => setPForm({ ...pForm, sku: e.target.value })} className="input-field" />
            </div>
            <div>
              <label className="label-text">Barcode (optional)</label>
              <input type="text" value={pForm.barcode} onChange={(e) => setPForm({ ...pForm, barcode: e.target.value })} className="input-field" />
            </div>
            <div>
              <label className="label-text">Unit</label>
              <input type="text" value={pForm.unit} onChange={(e) => setPForm({ ...pForm, unit: e.target.value })} placeholder="pcs / kg / btl" className="input-field" />
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Buying Cost ({curr})</label>
              <input required type="number" step="0.01" min="0" value={pForm.purchase_cost} onChange={(e) => setPForm({ ...pForm, purchase_cost: e.target.value })} className="input-field tabular-nums" />
            </div>
            <div>
              <label className="label-text">Selling Price ({curr})</label>
              <input required type="number" step="0.01" min="0" value={pForm.selling_price} onChange={(e) => setPForm({ ...pForm, selling_price: e.target.value })} className="input-field tabular-nums" />
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Current Quantity on Hand</label>
              <input type="number" min="0" value={pForm.quantity} onChange={(e) => setPForm({ ...pForm, quantity: e.target.value })} className="input-field tabular-nums" />
            </div>
            <div>
              <label className="label-text">Low-Stock Alert Threshold</label>
              <input type="number" min="0" value={pForm.low_stock_threshold} onChange={(e) => setPForm({ ...pForm, low_stock_threshold: e.target.value })} className="input-field tabular-nums" />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setAddOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Add Product</button>
          </div>
        </form>
      </Modal>

      {/* Stock Movement Modal */}
      <Modal
        open={!!mvTarget}
        onClose={() => setMvTarget(null)}
        title={mvTarget ? `Update Stock — ${mvTarget.name}` : "Update Stock"}
        subtitle={mvTarget ? `Current stock: ${mvTarget.quantity_on_hand} ${mvTarget.unit}` : ""}
      >
        <form onSubmit={handleRecordMovement} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Movement Type</label>
              <select value={mvForm.movement_type} onChange={(e) => setMvForm({ ...mvForm, movement_type: e.target.value })} className="input-field">
                <option value="purchase">Stock Purchase (Restock)</option>
                <option value="damaged">Damaged / Spoiled Goods</option>
                <option value="return_in">Customer Return (+ Stock)</option>
                <option value="return_out">Returned to Supplier (- Stock)</option>
                <option value="adjustment">Stock Count Adjustment (+/-)</option>
              </select>
            </div>
            <div>
              <label className="label-text">Quantity</label>
              <input required type="number" value={mvForm.quantity} onChange={(e) => setMvForm({ ...mvForm, quantity: e.target.value })} className="input-field tabular-nums" />
            </div>
          </div>
          {mvForm.movement_type === "purchase" && (
            <div>
              <label className="label-text">Unit Buying Cost ({curr}) — updates weighted average</label>
              <input type="number" step="0.01" min="0" value={mvForm.unit_cost} onChange={(e) => setMvForm({ ...mvForm, unit_cost: e.target.value })} className="input-field tabular-nums" />
            </div>
          )}
          <div>
            <label className="label-text">Notes</label>
            <input type="text" value={mvForm.notes} onChange={(e) => setMvForm({ ...mvForm, notes: e.target.value })} placeholder="Reason for stock update..." className="input-field" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setMvTarget(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Confirm Stock Update</button>
          </div>
        </form>
      </Modal>

      {/* Edit Product Modal */}
      <Modal
        open={!!editTarget}
        onClose={() => setEditTarget(null)}
        title={editTarget ? `Edit Product — ${editTarget.name}` : "Edit Product"}
        subtitle="Update selling price, buying cost, SKU, or reorder threshold."
      >
        {editTarget && (
          <form onSubmit={handleUpdateProduct} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="label-text">Product Name</label>
                <input required type="text" value={editForm.name} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} className="input-field" />
              </div>
              <div>
                <label className="label-text">Category</label>
                <input type="text" value={editForm.category} onChange={(e) => setEditForm({ ...editForm, category: e.target.value })} className="input-field" />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <label className="label-text">SKU</label>
                <input type="text" value={editForm.sku} onChange={(e) => setEditForm({ ...editForm, sku: e.target.value })} className="input-field" />
              </div>
              <div>
                <label className="label-text">Barcode</label>
                <input type="text" value={editForm.barcode} onChange={(e) => setEditForm({ ...editForm, barcode: e.target.value })} className="input-field" />
              </div>
              <div>
                <label className="label-text">Unit</label>
                <input type="text" value={editForm.unit} onChange={(e) => setEditForm({ ...editForm, unit: e.target.value })} className="input-field" />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <label className="label-text">Buying Cost ({curr})</label>
                <input required type="number" step="0.01" min="0" value={editForm.purchase_cost} onChange={(e) => setEditForm({ ...editForm, purchase_cost: e.target.value })} className="input-field tabular-nums" />
              </div>
              <div>
                <label className="label-text">Selling Price ({curr})</label>
                <input required type="number" step="0.01" min="0" value={editForm.selling_price} onChange={(e) => setEditForm({ ...editForm, selling_price: e.target.value })} className="input-field tabular-nums" />
              </div>
              <div>
                <label className="label-text">Low-Stock Alert</label>
                <input type="number" min="0" value={editForm.low_stock_threshold} onChange={(e) => setEditForm({ ...editForm, low_stock_threshold: e.target.value })} className="input-field tabular-nums" />
              </div>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-stone-200">
              <button type="button" onClick={() => handleArchiveProduct(editTarget)} className="text-xs font-semibold text-red-700 hover:underline">
                Archive Product
              </button>
              <div className="flex gap-2">
                <button type="button" onClick={() => setEditTarget(null)} className="btn-secondary">Cancel</button>
                <button type="submit" className="btn-primary">Save Changes</button>
              </div>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
