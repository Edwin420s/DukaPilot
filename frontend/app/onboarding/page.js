"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight, CheckCircle2, ChevronDown, ChevronUp, Package, Store, Wallet } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { parseMajorToMinor } from "@/lib/money";

export default function OnboardingPage() {
  const { loadSession, selectBusiness, showToast } = useApp();
  const router = useRouter();
  const [step, setStep] = useState(1);
  const [createdBiz, setCreatedBiz] = useState(null);
  const [accounts, setAccounts] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Step 1: Shop Profile
  const [shop, setShop] = useState({
    name: "",
    business_type: "Neighbourhood Minimart",
    location: "Nairobi, Kenya",
    phone: "",
    country_code: "KE",
    currency: "KES",
  });

  // Step 2: Opening Cash & M-Pesa balances + Optional 2-min M-Pesa Statement CSV import
  const [openingCash, setOpeningCash] = useState("");
  const [openingMpesa, setOpeningMpesa] = useState("");
  const [openingBank, setOpeningBank] = useState("");
  const [mpesaCsv, setMpesaCsv] = useState("");
  const [showMpesaImport, setShowMpesaImport] = useState(false);

  // Step 3: Optional first product + optional notebook migration (customer debt & supplier bill)
  const [prod, setProd] = useState({ name: "", unit: "pcs", purchase_cost: "", selling_price: "", quantity: "10" });
  const [showNotebookMigration, setShowNotebookMigration] = useState(false);
  const [openingCustomer, setOpeningCustomer] = useState({ name: "", phone: "", amount: "", due_days: "14" });
  const [openingSupplier, setOpeningSupplier] = useState({ name: "", phone: "", amount: "", due_days: "7" });

  async function handleStep1(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const biz = await apiRequest("/businesses", { method: "POST", body: shop });
      setCreatedBiz(biz);
      const accts = await apiRequest(`/businesses/${biz.id}/accounts?payment_only=true`);
      setAccounts(accts);
      await loadSession();
      selectBusiness(biz.id);
      setStep(2);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleStep2(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const byType = (t) => accounts.find((a) => a.account_type === t);
      const balances = [];
      const cashMin = parseMajorToMinor(openingCash);
      const mpesaMin = parseMajorToMinor(openingMpesa);
      const bankMin = parseMajorToMinor(openingBank);
      if (byType("cash") && cashMin > 0) balances.push({ account_id: byType("cash").id, amount_minor: cashMin });
      if (byType("mobile_money") && mpesaMin > 0) balances.push({ account_id: byType("mobile_money").id, amount_minor: mpesaMin });
      if (byType("bank") && bankMin > 0) balances.push({ account_id: byType("bank").id, amount_minor: bankMin });

      if (balances.length > 0) {
        await apiRequest(`/businesses/${createdBiz.id}/opening-balances`, {
          method: "POST",
          body: { balances },
        });
      }
      if (mpesaCsv.trim()) {
        await apiRequest(`/businesses/${createdBiz.id}/mpesa/statement/commit`, {
          method: "POST",
          body: { csv_content: mpesaCsv.trim() },
        });
      }
      setStep(3);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleFinish(e, skipProduct = false) {
    e?.preventDefault();
    setError("");
    setLoading(true);
    try {
      if (!skipProduct && prod.name.trim()) {
        await apiRequest(`/businesses/${createdBiz.id}/products`, {
          method: "POST",
          body: {
            name: prod.name.trim(),
            unit: prod.unit || "pcs",
            purchase_cost_minor: parseMajorToMinor(prod.purchase_cost),
            selling_price_minor: parseMajorToMinor(prod.selling_price),
            quantity_on_hand: parseInt(prod.quantity || "0", 10) || 0,
            low_stock_threshold: 5,
          },
        });
      }

      // Optional Day-1 migration of an existing customer balance
      const custAmt = parseMajorToMinor(openingCustomer.amount);
      if (!skipProduct && openingCustomer.name.trim() && custAmt > 0) {
        const cust = await apiRequest(`/businesses/${createdBiz.id}/customers`, {
          method: "POST",
          body: {
            name: openingCustomer.name.trim(),
            phone: openingCustomer.phone.trim(),
            notes: "Brought forward during shop onboarding",
          },
        });
        const dueDate = new Date(Date.now() + (parseInt(openingCustomer.due_days || "14", 10) || 14) * 86400000)
          .toISOString()
          .slice(0, 10);
        await apiRequest(`/businesses/${createdBiz.id}/credit-sales`, {
          method: "POST",
          body: {
            customer_id: cust.id,
            amount_minor: custAmt,
            due_date: dueDate,
            description: "Existing customer credit brought forward",
          },
        });
      }

      // Optional Day-1 migration of an existing unpaid supplier bill
      const supAmt = parseMajorToMinor(openingSupplier.amount);
      if (!skipProduct && openingSupplier.name.trim() && supAmt > 0) {
        const sup = await apiRequest(`/businesses/${createdBiz.id}/suppliers`, {
          method: "POST",
          body: {
            name: openingSupplier.name.trim(),
            phone: openingSupplier.phone.trim(),
            notes: "Brought forward during shop onboarding",
          },
        });
        const dueDate = new Date(Date.now() + (parseInt(openingSupplier.due_days || "7", 10) || 7) * 86400000)
          .toISOString()
          .slice(0, 10);
        await apiRequest(`/businesses/${createdBiz.id}/supplier-invoices`, {
          method: "POST",
          body: {
            supplier_id: sup.id,
            invoice_number: `OPEN-${Date.now().toString().slice(-6)}`,
            amount_minor: supAmt,
            due_date: dueDate,
            notes: "Existing supplier bill brought forward",
          },
        });
      }

      await apiRequest(`/businesses/${createdBiz.id}`, {
        method: "PATCH",
        body: { onboarding_completed: true },
      });
      await loadSession();
      showToast("Your shop is ready! Start recording sales or checking your cash.");
      router.push("/app");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-paper px-4 py-12">
      <div className="w-full max-w-xl">
        {/* Progress indicator */}
        <div className="mb-6 flex items-center justify-center gap-3">
          {[
            { n: 1, label: "Shop Profile", icon: Store },
            { n: 2, label: "Starting Money", icon: Wallet },
            { n: 3, label: "First Product", icon: Package },
          ].map((s) => {
            const Icon = s.icon;
            const active = step === s.n;
            const done = step > s.n;
            return (
              <div
                key={s.n}
                className={`flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-xs font-bold ${
                  active
                    ? "border-forest bg-forest text-white"
                    : done
                    ? "border-emerald-200 bg-forest-soft text-forest"
                    : "border-stone-200 bg-white text-stone-400"
                }`}
              >
                {done ? <CheckCircle2 className="h-3.5 w-3.5" /> : <Icon className="h-3.5 w-3.5" />}
                <span>{s.label}</span>
              </div>
            );
          })}
        </div>

        <div className="card p-7 sm:p-8">
          {step === 1 && (
            <form onSubmit={handleStep1} className="space-y-4">
              <h1 className="text-2xl font-extrabold text-ink">Tell us about your shop</h1>
              <p className="text-sm text-stone-600">
                DukaPilot will automatically set up your Cash Box, M-Pesa Till, Bank account, and expense categories.
              </p>

              <div>
                <label className="label-text">Shop Name</label>
                <input
                  type="text"
                  required
                  value={shop.name}
                  onChange={(e) => setShop({ ...shop, name: e.target.value })}
                  placeholder="e.g. Baraka Corner Minimart"
                  className="input-field"
                />
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="label-text">Shop Type</label>
                  <select
                    value={shop.business_type}
                    onChange={(e) => setShop({ ...shop, business_type: e.target.value })}
                    className="input-field"
                  >
                    <option>Neighbourhood Minimart</option>
                    <option>Duka / Retail Shop</option>
                    <option>Wholesale Store</option>
                    <option>Hardware Shop</option>
                    <option>Pharmacy / Chemist</option>
                    <option>Clothing / Boutique</option>
                    <option>Other Small Business</option>
                  </select>
                </div>
                <div>
                  <label className="label-text">Town / Estate</label>
                  <input
                    type="text"
                    value={shop.location}
                    onChange={(e) => setShop({ ...shop, location: e.target.value })}
                    className="input-field"
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="label-text">Currency</label>
                  <select
                    value={shop.currency}
                    onChange={(e) => setShop({ ...shop, currency: e.target.value })}
                    className="input-field"
                  >
                    <option value="KES">KES — Kenyan Shilling</option>
                    <option value="UGX">UGX — Ugandan Shilling</option>
                    <option value="TZS">TZS — Tanzanian Shilling</option>
                    <option value="RWF">RWF — Rwandan Franc</option>
                    <option value="USD">USD — US Dollar</option>
                  </select>
                </div>
                <div>
                  <label className="label-text">Shop Phone (optional)</label>
                  <input
                    type="text"
                    value={shop.phone}
                    onChange={(e) => setShop({ ...shop, phone: e.target.value })}
                    placeholder="+254 7..."
                    className="input-field"
                  />
                </div>
              </div>

              {error && <div className="rounded-xl bg-red-50 px-4 py-2 text-sm text-red-700">{error}</div>}
              <button type="submit" disabled={loading} className="btn-primary w-full py-3">
                {loading ? "Creating shop..." : "Next: Enter Starting Cash & M-Pesa"}
                <ArrowRight className="h-4 w-4" />
              </button>
            </form>
          )}

          {step === 2 && (
            <form onSubmit={handleStep2} className="space-y-4">
              <h1 className="text-2xl font-extrabold text-ink">How much money is in your shop right now?</h1>
              <p className="text-sm text-stone-600">
                Entering your current starting balances makes your Cash &amp; Safe-to-Spend numbers accurate from day one. (Leave blank if starting from 0.)
              </p>

              <div>
                <label className="label-text">Cash Box Balance ({shop.currency})</label>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={openingCash}
                  onChange={(e) => setOpeningCash(e.target.value)}
                  placeholder="e.g. 15000"
                  className="input-field text-lg font-bold tabular-nums"
                />
              </div>

              <div>
                <label className="label-text">M-Pesa Business Till Balance ({shop.currency})</label>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={openingMpesa}
                  onChange={(e) => setOpeningMpesa(e.target.value)}
                  placeholder="e.g. 25000"
                  className="input-field text-lg font-bold tabular-nums"
                />
              </div>

              <div>
                <label className="label-text">Business Bank Balance ({shop.currency})</label>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={openingBank}
                  onChange={(e) => setOpeningBank(e.target.value)}
                  placeholder="e.g. 50000"
                  className="input-field text-lg font-bold tabular-nums"
                />
              </div>

              <div className="rounded-2xl border border-stone-200 bg-stone-50/70 p-4">
                <button
                  type="button"
                  onClick={() => setShowMpesaImport((v) => !v)}
                  className="flex w-full items-center justify-between text-left text-xs font-bold text-ink"
                >
                  <span>Want an instant Day-1 dashboard? Import last month&apos;s M-Pesa CSV (optional)</span>
                  {showMpesaImport ? <ChevronUp className="h-4 w-4 text-stone-500" /> : <ChevronDown className="h-4 w-4 text-stone-500" />}
                </button>
                {showMpesaImport && (
                  <div className="mt-3 space-y-2 border-t border-stone-200 pt-3">
                    <p className="text-[11px] text-stone-600">
                      Upload or paste a Safaricom M-Pesa CSV statement — DukaPilot fills your sales, expenses, and forecasts in seconds.
                    </p>
                    <input
                      type="file"
                      accept=".csv,text/csv"
                      onChange={async (e) => {
                        const f = e.target.files?.[0];
                        if (f) setMpesaCsv(await f.text());
                      }}
                      className="block w-full text-xs text-stone-600"
                    />
                    <textarea
                      rows={3}
                      value={mpesaCsv}
                      onChange={(e) => setMpesaCsv(e.target.value)}
                      placeholder="Receipt No.,Completion Time,Details,Paid In,Withdrawn"
                      className="input-field font-mono text-xs"
                    />
                  </div>
                )}
              </div>

              {error && <div className="rounded-xl bg-red-50 px-4 py-2 text-sm text-red-700">{error}</div>}
              <div className="flex justify-between gap-3 pt-2">
                <button type="button" onClick={() => setStep(3)} className="btn-secondary">
                  Skip for Now
                </button>
                <button type="submit" disabled={loading} className="btn-primary flex-1">
                  {loading ? "Saving..." : "Save Balances & Continue"}
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </form>
          )}

          {step === 3 && (
            <form onSubmit={(e) => handleFinish(e, false)} className="space-y-4">
              <h1 className="text-2xl font-extrabold text-ink">Add your first fast-selling product</h1>
              <p className="text-sm text-stone-600">
                You can add more products or import a whole Excel/CSV price list anytime from Inventory or Reports.
              </p>

              <div className="grid gap-4 sm:grid-cols-3">
                <div className="sm:col-span-2">
                  <label className="label-text">Product Name</label>
                  <input
                    type="text"
                    value={prod.name}
                    onChange={(e) => setProd({ ...prod, name: e.target.value })}
                    placeholder="e.g. Jogoo Maize Flour 2kg"
                    className="input-field"
                  />
                </div>
                <div>
                  <label className="label-text">Unit</label>
                  <input
                    type="text"
                    value={prod.unit}
                    onChange={(e) => setProd({ ...prod, unit: e.target.value })}
                    placeholder="pkt / kg / btl"
                    className="input-field"
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <label className="label-text">Buying Cost ({shop.currency})</label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={prod.purchase_cost}
                    onChange={(e) => setProd({ ...prod, purchase_cost: e.target.value })}
                    placeholder="145"
                    className="input-field tabular-nums"
                  />
                </div>
                <div>
                  <label className="label-text">Selling Price ({shop.currency})</label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={prod.selling_price}
                    onChange={(e) => setProd({ ...prod, selling_price: e.target.value })}
                    placeholder="175"
                    className="input-field tabular-nums"
                  />
                </div>
                <div>
                  <label className="label-text">Current Stock</label>
                  <input
                    type="number"
                    min="0"
                    value={prod.quantity}
                    onChange={(e) => setProd({ ...prod, quantity: e.target.value })}
                    className="input-field tabular-nums"
                  />
                </div>
              </div>

              {/* Optional Day-1 Notebook Migration: Existing Customer Credit & Supplier Bill */}
              <div className="rounded-2xl border border-stone-200 bg-stone-50/70 p-4">
                <button
                  type="button"
                  onClick={() => setShowNotebookMigration((v) => !v)}
                  className="flex w-full items-center justify-between text-left text-xs font-bold text-ink"
                >
                  <span>Migrating from a paper book? Add an existing customer debt or supplier bill (optional)</span>
                  {showNotebookMigration ? (
                    <ChevronUp className="h-4 w-4 text-stone-500" />
                  ) : (
                    <ChevronDown className="h-4 w-4 text-stone-500" />
                  )}
                </button>
                {showNotebookMigration && (
                  <div className="mt-4 space-y-4 border-t border-stone-200 pt-3">
                    <div>
                      <div className="text-xs font-bold text-forest">Customer Who Already Owes You</div>
                      <div className="mt-2 grid gap-3 sm:grid-cols-3">
                        <input
                          type="text"
                          value={openingCustomer.name}
                          onChange={(e) => setOpeningCustomer({ ...openingCustomer, name: e.target.value })}
                          placeholder="Customer name"
                          className="input-field"
                        />
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          value={openingCustomer.amount}
                          onChange={(e) => setOpeningCustomer({ ...openingCustomer, amount: e.target.value })}
                          placeholder={`Amount (${shop.currency})`}
                          className="input-field tabular-nums"
                        />
                        <input
                          type="number"
                          min="1"
                          value={openingCustomer.due_days}
                          onChange={(e) => setOpeningCustomer({ ...openingCustomer, due_days: e.target.value })}
                          placeholder="Due in days (14)"
                          className="input-field tabular-nums"
                        />
                      </div>
                    </div>

                    <div>
                      <div className="text-xs font-bold text-amber-800">Supplier Bill You Still Need to Pay</div>
                      <div className="mt-2 grid gap-3 sm:grid-cols-3">
                        <input
                          type="text"
                          value={openingSupplier.name}
                          onChange={(e) => setOpeningSupplier({ ...openingSupplier, name: e.target.value })}
                          placeholder="Supplier name"
                          className="input-field"
                        />
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          value={openingSupplier.amount}
                          onChange={(e) => setOpeningSupplier({ ...openingSupplier, amount: e.target.value })}
                          placeholder={`Amount (${shop.currency})`}
                          className="input-field tabular-nums"
                        />
                        <input
                          type="number"
                          min="1"
                          value={openingSupplier.due_days}
                          onChange={(e) => setOpeningSupplier({ ...openingSupplier, due_days: e.target.value })}
                          placeholder="Due in days (7)"
                          className="input-field tabular-nums"
                        />
                      </div>
                    </div>
                  </div>
                )}
              </div>

              {error && <div className="rounded-xl bg-red-50 px-4 py-2 text-sm text-red-700">{error}</div>}
              <div className="flex justify-between gap-3 pt-2">
                <button type="button" onClick={() => handleFinish(null, true)} className="btn-secondary">
                  Skip &amp; Open Dashboard
                </button>
                <button type="submit" disabled={loading} className="btn-primary flex-1">
                  {loading ? "Finishing..." : "Finish Setup & Open My Shop"}
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
