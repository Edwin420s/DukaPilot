"use client";

import { useEffect, useState } from "react";
import {
  ArrowLeftRight,
  Banknote,
  HandCoins,
  PackagePlus,
  Receipt,
  ShoppingBag,
  UserMinus,
  Wallet,
  WifiOff,
} from "lucide-react";
import Modal from "./Modal";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney, parseMajorToMinor } from "@/lib/money";
import {
  cacheBusinessData,
  createOperationId,
  readCachedBusinessData,
  saveOfflineOperation,
} from "@/lib/offlineStore";

const RECORD_TYPES = [
  { id: "cash_sale", label: "Sale (Cash / M-Pesa)", sw: "Mauzo (Taslimu/M-Pesa)", icon: ShoppingBag, hint: "Money received from a customer right now." },
  { id: "credit_sale", label: "Credit Sale", sw: "Mauzo ya Mkopo", icon: HandCoins, hint: "Customer takes goods now and pays later." },
  { id: "customer_payment", label: "Customer Paid Debt", sw: "Mteja Amelipa Deni", icon: Banknote, hint: "Reduces customer credit balance and adds money." },
  { id: "expense", label: "Shop Expense", sw: "Matumizi ya Duka", icon: Receipt, hint: "Rent, electricity, wages, transport, packaging." },
  { id: "stock_purchase", label: "Buy Stock", sw: "Nunua Mzigo", icon: PackagePlus, hint: "Restocking goods (paid now or on supplier credit)." },
  { id: "owner_withdrawal", label: "Personal Withdrawal", sw: "Matumizi Binafsi", icon: UserMinus, hint: "Money taken for home/personal use — never mixed with shop expenses." },
  { id: "owner_contribution", label: "Add Own Money", sw: "Weka Mtaji Wako", icon: Wallet, hint: "Owner cash added to boost the shop — never counted as sales." },
  { id: "account_transfer", label: "Move Money", sw: "Hamisha Pesa", icon: ArrowLeftRight, hint: "Move money between Cash Box, M-Pesa Till, and Bank." },
];

export default function QuickRecordModal() {
  const {
    activeBusiness,
    activeBusinessId,
    quickRecordOpen,
    setQuickRecordOpen,
    quickRecordInitialType,
    effectiveOnline,
    refreshPendingOps,
    triggerRefresh,
    showToast,
    lang,
  } = useApp();

  const [txType, setTxType] = useState("cash_sale");
  const [amount, setAmount] = useState("");
  const [paymentMethod, setPaymentMethod] = useState("cash");
  const [accountId, setAccountId] = useState("");
  const [counterAccountId, setCounterAccountId] = useState("");
  const [expenseCategoryId, setExpenseCategoryId] = useState("");
  const [customerId, setCustomerId] = useState("");
  const [supplierId, setSupplierId] = useState("");
  const [productId, setProductId] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [dueDate, setDueDate] = useState("");
  const [mpesaRef, setMpesaRef] = useState("");
  const [description, setDescription] = useState("");
  const [txDate, setTxDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const [accounts, setAccounts] = useState([]);
  const [products, setProducts] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [expCats, setExpCats] = useState([]);

  useEffect(() => {
    if (quickRecordOpen) {
      setTxType(quickRecordInitialType || "cash_sale");
      setError("");
      setAmount("");
      setMpesaRef("");
      setDescription("");
      setProductId("");
      setQuantity("1");
      const in7 = new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10);
      setDueDate(in7);
    }
  }, [quickRecordOpen, quickRecordInitialType]);

  useEffect(() => {
    if (!quickRecordOpen || !activeBusinessId) return;
    let alive = true;

    async function loadLookups() {
      if (effectiveOnline) {
        try {
          const [a, p, c, s, e] = await Promise.all([
            apiRequest(`/businesses/${activeBusinessId}/accounts?payment_only=true`),
            apiRequest(`/businesses/${activeBusinessId}/products`),
            apiRequest(`/businesses/${activeBusinessId}/customers`),
            apiRequest(`/businesses/${activeBusinessId}/suppliers`),
            apiRequest(`/businesses/${activeBusinessId}/expense-categories`),
          ]);
          if (!alive) return;
          setAccounts(a);
          setProducts(p);
          setCustomers(c);
          setSuppliers(s);
          setExpCats(e);
          if (a.length > 0 && !accountId) setAccountId(a[0].id);
          if (a.length > 1 && !counterAccountId) setCounterAccountId(a[1].id);
          if (e.length > 0 && !expenseCategoryId) setExpenseCategoryId(e[0].id);
          await Promise.all([
            cacheBusinessData(activeBusinessId, "accounts", a),
            cacheBusinessData(activeBusinessId, "products", p),
            cacheBusinessData(activeBusinessId, "customers", c),
            cacheBusinessData(activeBusinessId, "suppliers", s),
            cacheBusinessData(activeBusinessId, "expCats", e),
          ]);
          return;
        } catch {
          // fallback to IndexedDB cache
        }
      }
      const [a, p, c, s, e] = await Promise.all([
        readCachedBusinessData(activeBusinessId, "accounts"),
        readCachedBusinessData(activeBusinessId, "products"),
        readCachedBusinessData(activeBusinessId, "customers"),
        readCachedBusinessData(activeBusinessId, "suppliers"),
        readCachedBusinessData(activeBusinessId, "expCats"),
      ]);
      if (!alive) return;
      if (a) { setAccounts(a); if (!accountId && a[0]) setAccountId(a[0].id); }
      if (p) setProducts(p);
      if (c) setCustomers(c);
      if (s) setSuppliers(s);
      if (e) { setExpCats(e); if (!expenseCategoryId && e[0]) setExpenseCategoryId(e[0].id); }
    }

    loadLookups();
    return () => { alive = false; };
  }, [quickRecordOpen, activeBusinessId, effectiveOnline]);

  // Auto-calculate amount when product & quantity selected
  useEffect(() => {
    if (!productId) return;
    const prod = products.find((p) => p.id === productId);
    if (!prod) return;
    const q = Math.max(1, parseInt(quantity || "1", 10) || 1);
    const unitMinor = txType === "stock_purchase" ? prod.purchase_cost_minor : prod.selling_price_minor;
    if (unitMinor > 0) {
      const total = (unitMinor * q) / 100;
      setAmount(String(total));
    }
  }, [productId, quantity, txType, products]);

  // Auto-select matching payment account when payment method changes
  useEffect(() => {
    if (!accounts.length) return;
    const wanted = paymentMethod === "mpesa" ? "mobile_money" : paymentMethod === "bank" ? "bank" : "cash";
    const match = accounts.find((a) => a.account_type === wanted);
    if (match) setAccountId(match.id);
  }, [paymentMethod, accounts]);

  const activeMeta = RECORD_TYPES.find((r) => r.id === txType) || RECORD_TYPES[0];
  const currency = activeBusiness?.currency || "KES";
  const amountMinor = parseMajorToMinor(amount);

  async function handleSubmit(e, saveAsDraft = false) {
    e?.preventDefault();
    setError("");
    if (!activeBusinessId) return;
    if (amountMinor <= 0) {
      setError("Please enter an amount greater than 0.");
      return;
    }

    const payload = {
      tx_type: txType,
      amount_minor: amountMinor,
      tx_date: txDate,
      payment_method: txType === "credit_sale" ? "credit" : paymentMethod,
      account_id: txType === "credit_sale" || (txType === "stock_purchase" && paymentMethod === "credit") ? null : accountId || null,
      counter_account_id: txType === "account_transfer" ? counterAccountId || null : null,
      expense_category_id: txType === "expense" ? expenseCategoryId || null : null,
      customer_id: txType === "credit_sale" || txType === "customer_payment" ? customerId || null : null,
      supplier_id: txType === "stock_purchase" || txType === "supplier_payment" ? supplierId || null : null,
      product_id: ["cash_sale", "credit_sale", "stock_purchase"].includes(txType) && productId ? productId : null,
      quantity: ["cash_sale", "credit_sale", "stock_purchase"].includes(txType) && productId ? Math.max(1, parseInt(quantity || "1", 10)) : null,
      due_date: txType === "credit_sale" || (txType === "stock_purchase" && paymentMethod === "credit") ? dueDate : null,
      mpesa_reference: paymentMethod === "mpesa" && mpesaRef.trim() ? mpesaRef.trim().toUpperCase() : null,
      description: description.trim() || activeMeta.label,
      source: effectiveOnline ? "web" : "offline_sync",
    };

    if (saveAsDraft || !effectiveOnline) {
      await saveOfflineOperation(activeBusinessId, payload, saveAsDraft ? "draft" : "pending_sync");
      await refreshPendingOps(activeBusinessId);
      setQuickRecordOpen(false);
      showToast(
        saveAsDraft
          ? "Saved locally as a Draft. Review & submit anytime under Activity."
          : "Saved offline (Pending Sync). It will sync automatically when your connection returns.",
        "warning"
      );
      return;
    }

    setSubmitting(true);
    try {
      await apiRequest(`/businesses/${activeBusinessId}/transactions`, {
        method: "POST",
        body: payload,
        idempotencyKey: createOperationId(),
      });
      setQuickRecordOpen(false);
      triggerRefresh();
      showToast(`${activeMeta.label} (${formatMoney(amountMinor, currency)}) recorded and confirmed.`);
    } catch (err) {
      setError(err.message || "Could not record transaction. Please check your entries.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal
      open={quickRecordOpen}
      onClose={() => setQuickRecordOpen(false)}
      title={lang === "sw" ? "Rekodi Muamala wa Duka" : "Record Shop Activity"}
      subtitle={
        effectiveOnline
          ? lang === "sw"
            ? "Kila muamala unasasisha salio lako la pesa na faida mara moja."
            : "Every entry updates your cash balances, working capital, and reports accurately."
          : "You are offline — entries will be stored safely on this device as Pending Sync."
      }
      maxWidth="max-w-2xl"
    >
      {!effectiveOnline && (
        <div className="mb-4 flex items-center gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-900">
          <WifiOff className="h-4 w-4 shrink-0" />
          <span>Offline Mode active: this entry will be queued locally as Pending Sync (not confirmed until synced).</span>
        </div>
      )}

      {/* Action Type Picker */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {RECORD_TYPES.map((item) => {
          const Icon = item.icon;
          const active = txType === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setTxType(item.id);
                setError("");
                if (item.id === "credit_sale") setPaymentMethod("credit");
                else if (paymentMethod === "credit") setPaymentMethod("cash");
              }}
              className={`flex flex-col items-start gap-1.5 rounded-xl border p-3 text-left transition ${
                active
                  ? "border-forest bg-forest-soft text-forest shadow-sm"
                  : "border-stone-200 bg-white text-stone-700 hover:border-stone-300 hover:bg-stone-50"
              }`}
            >
              <Icon className="h-4 w-4" />
              <span className="text-xs font-semibold leading-tight">{lang === "sw" ? item.sw : item.label}</span>
            </button>
          );
        })}
      </div>

      <p className="mt-3 rounded-xl bg-stone-50 px-3.5 py-2 text-xs text-stone-600">{activeMeta.hint}</p>

      <form onSubmit={(e) => handleSubmit(e, false)} className="mt-4 space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="label-text">Amount ({currency})</label>
            <input
              type="number"
              step="0.01"
              min="0.01"
              required
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              placeholder="e.g. 2500"
              className="input-field text-lg font-bold tabular-nums"
            />
          </div>
          <div>
            <label className="label-text">Date</label>
            <input type="date" value={txDate} onChange={(e) => setTxDate(e.target.value)} className="input-field" required />
          </div>
        </div>

        {/* Optional Product Selector for Sales & Stock Purchases */}
        {["cash_sale", "credit_sale", "stock_purchase"].includes(txType) && (
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="sm:col-span-2">
              <label className="label-text">Product (optional — auto-updates stock)</label>
              <select value={productId} onChange={(e) => setProductId(e.target.value)} className="input-field">
                <option value="">General amount (no specific item)</option>
                {products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.quantity_on_hand} {p.unit} in stock — {formatMoney(p.selling_price_minor, currency)})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="label-text">Quantity</label>
              <input
                type="number"
                min="1"
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                disabled={!productId}
                className="input-field tabular-nums"
              />
            </div>
          </div>
        )}

        {/* Customer selector for Credit Sale & Repayment */}
        {["credit_sale", "customer_payment"].includes(txType) && (
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Customer</label>
              <select required value={customerId} onChange={(e) => setCustomerId(e.target.value)} className="input-field">
                <option value="">Select customer...</option>
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} {c.outstanding_balance_minor > 0 ? `(Owes ${formatMoney(c.outstanding_balance_minor, currency)})` : ""}
                  </option>
                ))}
              </select>
            </div>
            {txType === "credit_sale" && (
              <div>
                <label className="label-text">Agreed Due Date</label>
                <input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} className="input-field" required />
              </div>
            )}
          </div>
        )}

        {/* Supplier selector for Stock Purchase / Supplier Payment */}
        {["stock_purchase", "supplier_payment"].includes(txType) && (
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Supplier {txType === "stock_purchase" && paymentMethod !== "credit" ? "(optional)" : ""}</label>
              <select
                required={txType === "supplier_payment" || paymentMethod === "credit"}
                value={supplierId}
                onChange={(e) => setSupplierId(e.target.value)}
                className="input-field"
              >
                <option value="">Select supplier...</option>
                {suppliers.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} {s.outstanding_payable_minor > 0 ? `(Owed ${formatMoney(s.outstanding_payable_minor, currency)})` : ""}
                  </option>
                ))}
              </select>
            </div>
            {txType === "stock_purchase" && paymentMethod === "credit" && (
              <div>
                <label className="label-text">Supplier Bill Due Date</label>
                <input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} className="input-field" required />
              </div>
            )}
          </div>
        )}

        {/* Expense Category */}
        {txType === "expense" && (
          <div>
            <label className="label-text">Expense Category</label>
            <select value={expenseCategoryId} onChange={(e) => setExpenseCategoryId(e.target.value)} className="input-field">
              {expCats.map((cat) => (
                <option key={cat.id} value={cat.id}>{cat.name}</option>
              ))}
            </select>
          </div>
        )}

        {/* Payment Method & Account */}
        {txType !== "credit_sale" && (
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">How was money moved?</label>
              <select value={paymentMethod} onChange={(e) => setPaymentMethod(e.target.value)} className="input-field">
                <option value="cash">Cash</option>
                <option value="mpesa">M-Pesa</option>
                <option value="bank">Bank Transfer</option>
                {txType === "stock_purchase" && <option value="credit">On Supplier Credit (Pay Later)</option>}
              </select>
            </div>

            {!(txType === "stock_purchase" && paymentMethod === "credit") && (
              <div>
                <label className="label-text">{txType === "account_transfer" ? "From Account" : "Money Account"}</label>
                <select value={accountId} onChange={(e) => setAccountId(e.target.value)} className="input-field">
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name} ({formatMoney(a.balance_minor, currency)})
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>
        )}

        {txType === "account_transfer" && (
          <div>
            <label className="label-text">To Account</label>
            <select value={counterAccountId} onChange={(e) => setCounterAccountId(e.target.value)} className="input-field">
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} ({formatMoney(a.balance_minor, currency)})
                </option>
              ))}
            </select>
          </div>
        )}

        {paymentMethod === "mpesa" && txType !== "credit_sale" && (
          <div>
            <label className="label-text">M-Pesa Reference Code (optional)</label>
            <input
              type="text"
              value={mpesaRef}
              onChange={(e) => setMpesaRef(e.target.value)}
              placeholder="e.g. SJP48K2M1Q"
              className="input-field uppercase"
            />
            <p className="mt-1 text-[11px] text-stone-500">
              Manually typed M-Pesa codes are marked &ldquo;Manually Recorded&rdquo; until verified via M-Pesa settlement.
            </p>
          </div>
        )}

        <div>
          <label className="label-text">Short Note</label>
          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="e.g. Morning counter sales, Electricity tokens, School fees withdrawal..."
            className="input-field"
          />
        </div>

        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
            {error}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-stone-200 pt-4">
          <button
            type="button"
            onClick={() => handleSubmit(null, true)}
            className="btn-secondary"
          >
            Save as Draft
          </button>
          <div className="flex items-center gap-2">
            <button type="button" onClick={() => setQuickRecordOpen(false)} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={submitting} className="btn-primary">
              {submitting
                ? "Saving..."
                : effectiveOnline
                ? `Confirm ${amountMinor > 0 ? formatMoney(amountMinor, currency) : ""}`
                : "Queue Offline (Pending Sync)"}
            </button>
          </div>
        </div>
      </form>
    </Modal>
  );
}
