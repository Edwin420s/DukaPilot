"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Camera,
  CheckCircle2,
  CreditCard,
  MessageSquareText,
  Minus,
  Plus,
  Printer,
  ScanBarcode,
  Search,
  Share2,
  ShoppingBag,
  Smartphone,
  Trash2,
  Wallet,
  X,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney } from "@/lib/money";
import {
  cacheBusinessData,
  createOperationId,
  readCachedBusinessData,
  saveOfflineOperation,
} from "@/lib/offlineStore";
import Modal from "@/components/ui/Modal";

export default function QuickSellPosPage() {
  const {
    activeBusiness,
    activeBusinessId,
    effectiveOnline,
    lang,
    refreshPendingOps,
    refreshTick,
    showToast,
    triggerRefresh,
  } = useApp();

  const [products, setProducts] = useState([]);
  const [accounts, setAccounts] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("ALL");
  const [basket, setBasket] = useState([]);
  const [paymentMethod, setPaymentMethod] = useState("cash"); // cash | mpesa | bank | credit
  const [customerId, setCustomerId] = useState("");
  const [discountMajor, setDiscountMajor] = useState("");
  const [mpesaRef, setMpesaRef] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // M-Pesa SMS paste modal
  const [smsOpen, setSmsOpen] = useState(false);
  const [smsText, setSmsText] = useState("");
  const [smsParsing, setSmsParsing] = useState(false);
  const [smsResult, setSmsResult] = useState(null);

  // Camera barcode scanner modal
  const [scannerOpen, setScannerOpen] = useState(false);
  const [scannerStatus, setScannerStatus] = useState("");
  const [manualBarcode, setManualBarcode] = useState("");
  const videoRef = useRef(null);
  const streamRef = useRef(null);

  // Post-sale receipt modal
  const [receipt, setReceipt] = useState(null);

  const cur = activeBusiness?.currency || "KES";

  const loadPosData = useCallback(async () => {
    if (!activeBusinessId) return;
    setLoading(true);
    try {
      if (effectiveOnline) {
        const [prods, accts, custs] = await Promise.all([
          apiRequest(`/businesses/${activeBusinessId}/products`),
          apiRequest(`/businesses/${activeBusinessId}/accounts`),
          apiRequest(`/businesses/${activeBusinessId}/customers`),
        ]);
        setProducts(prods || []);
        setAccounts(accts || []);
        setCustomers(custs || []);
        await Promise.all([
          cacheBusinessData(activeBusinessId, "pos_products", prods || []),
          cacheBusinessData(activeBusinessId, "pos_accounts", accts || []),
          cacheBusinessData(activeBusinessId, "pos_customers", custs || []),
        ]);
      } else {
        const [prods, accts, custs] = await Promise.all([
          readCachedBusinessData(activeBusinessId, "pos_products"),
          readCachedBusinessData(activeBusinessId, "pos_accounts"),
          readCachedBusinessData(activeBusinessId, "pos_customers"),
        ]);
        setProducts(prods || []);
        setAccounts(accts || []);
        setCustomers(custs || []);
      }
    } catch (err) {
      showToast(err.message || "Could not load products for Quick Sell", "error");
    } finally {
      setLoading(false);
    }
  }, [activeBusinessId, effectiveOnline, showToast]);

  useEffect(() => {
    loadPosData();
  }, [loadPosData, refreshTick]);

  const categories = useMemo(() => {
    const set = new Set(products.filter((p) => p.is_active !== false).map((p) => p.category || "General"));
    return ["ALL", ...Array.from(set).sort()];
  }, [products]);

  const filteredProducts = useMemo(() => {
    const q = search.trim().toLowerCase();
    return products.filter((p) => {
      if (p.is_active === false) return false;
      if (category !== "ALL" && (p.category || "General") !== category) return false;
      if (!q) return true;
      return (
        (p.name || "").toLowerCase().includes(q) ||
        (p.sku || "").toLowerCase().includes(q) ||
        (p.barcode || "").toLowerCase().includes(q)
      );
    });
  }, [products, category, search]);

  const selectedAccount = useMemo(() => {
    if (paymentMethod === "credit") return null;
    if (paymentMethod === "mpesa") {
      return accounts.find((a) => a.account_type === "mpesa") || accounts[0] || null;
    }
    if (paymentMethod === "bank") {
      return accounts.find((a) => a.account_type === "bank") || accounts[0] || null;
    }
    return accounts.find((a) => a.account_type === "cash") || accounts[0] || null;
  }, [accounts, paymentMethod]);

  const addToBasket = useCallback(
    (product) => {
      setBasket((prev) => {
        const existing = prev.find((i) => i.product.id === product.id);
        const maxQty = Number(product.quantity_on_hand || 0);
        if (existing) {
          if (!activeBusiness?.allow_negative_stock && existing.quantity + 1 > maxQty) {
            showToast(`Only ${maxQty} ${product.unit || "units"} of ${product.name} in stock.`, "warning");
            return prev;
          }
          return prev.map((i) => (i.product.id === product.id ? { ...i, quantity: i.quantity + 1 } : i));
        }
        if (!activeBusiness?.allow_negative_stock && maxQty <= 0) {
          showToast(`${product.name} is currently out of stock.`, "warning");
          return prev;
        }
        return [...prev, { product, quantity: 1 }];
      });
    },
    [activeBusiness?.allow_negative_stock, showToast]
  );

  function updateQty(productId, delta) {
    setBasket((prev) =>
      prev
        .map((item) => {
          if (item.product.id !== productId) return item;
          const next = item.quantity + delta;
          if (next <= 0) return null;
          if (!activeBusiness?.allow_negative_stock && next > Number(item.product.quantity_on_hand || 0)) {
            showToast(`Max stock reached for ${item.product.name}.`, "warning");
            return item;
          }
          return { ...item, quantity: next };
        })
        .filter(Boolean)
    );
  }

  const subtotalMinor = useMemo(
    () => basket.reduce((sum, item) => sum + Number(item.product.selling_price_minor || 0) * item.quantity, 0),
    [basket]
  );
  const discountMinor = Math.max(0, Math.round(Number(discountMajor || 0) * 100));
  const totalMinor = Math.max(0, subtotalMinor - discountMinor);

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  }, []);

  useEffect(() => {
    if (!scannerOpen) {
      stopCamera();
      return;
    }
    let cancelled = false;
    let rafId = null;

    async function startScanner() {
      if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
        setScannerStatus("Camera unavailable on this device — type or scan with a USB barcode reader below.");
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "environment" },
        });
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        if ("BarcodeDetector" in window) {
          setScannerStatus("Point your phone camera at any product barcode...");
          const detector = new window.BarcodeDetector({
            formats: ["ean_13", "ean_8", "code_128", "upc_a", "upc_e", "qr_code"],
          });
          const tick = async () => {
            if (cancelled || !videoRef.current) return;
            try {
              const codes = await detector.detect(videoRef.current);
              if (codes && codes.length > 0) {
                const raw = codes[0].rawValue;
                handleBarcodeLookup(raw);
                setScannerOpen(false);
                return;
              }
            } catch {
              // continue scanning
            }
            rafId = requestAnimationFrame(tick);
          };
          rafId = requestAnimationFrame(tick);
        } else {
          setScannerStatus("Camera live — native BarcodeDetector not supported in this browser; type or scan barcode below.");
        }
      } catch {
        setScannerStatus("Camera permission denied or unavailable — enter or scan barcode manually below.");
      }
    }

    startScanner();
    return () => {
      cancelled = true;
      if (rafId) cancelAnimationFrame(rafId);
      stopCamera();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scannerOpen, stopCamera]);

  function handleBarcodeLookup(code) {
    const clean = (code || "").trim().toLowerCase();
    if (!clean) return;
    const found = products.find(
      (p) => (p.barcode || "").toLowerCase() === clean || (p.sku || "").toLowerCase() === clean
    );
    if (found) {
      addToBasket(found);
      showToast(`Added ${found.name} (${code})`);
      setManualBarcode("");
    } else {
      showToast(`No product matched barcode/SKU "${code}".`, "warning");
    }
  }

  async function handleParseMpesaSms() {
    if (!smsText.trim() || !activeBusinessId) return;
    setSmsParsing(true);
    try {
      const res = await apiRequest(`/businesses/${activeBusinessId}/mpesa/parse-sms`, {
        method: "POST",
        body: { sms_text: smsText.trim() },
      });
      setSmsResult(res);
      if (res.mpesa_receipt) setMpesaRef(res.mpesa_receipt);
      setPaymentMethod("mpesa");
      if (res.matched_customer_id) setCustomerId(res.matched_customer_id);
      showToast(`Parsed M-Pesa ${res.mpesa_receipt || "SMS"} (${formatMoney(res.amount_minor, cur)}).`);
    } catch (err) {
      showToast(err.message || "Could not parse M-Pesa SMS", "error");
    } finally {
      setSmsParsing(false);
    }
  }

  async function handleCheckout() {
    if (!activeBusinessId || basket.length === 0) return;
    if (paymentMethod === "credit" && !customerId) {
      showToast("Please choose a customer for a credit sale.", "error");
      return;
    }
    if (discountMinor >= subtotalMinor) {
      showToast("Discount must be less than basket subtotal.", "error");
      return;
    }
    setSubmitting(true);
    try {
      if (!effectiveOnline) {
        for (const item of basket) {
          const lineTotal = Number(item.product.selling_price_minor) * item.quantity;
          const opId = createOperationId();
          await saveOfflineOperation(
            activeBusinessId,
            {
              tx_type: paymentMethod === "credit" ? "credit_sale" : "cash_sale",
              amount_minor: lineTotal,
              account_id: paymentMethod === "credit" ? null : selectedAccount?.id || null,
              customer_id: customerId || null,
              product_id: item.product.id,
              quantity: item.quantity,
              payment_method: paymentMethod,
              mpesa_reference: paymentMethod === "mpesa" ? mpesaRef.trim() || null : null,
              description: `POS Offline Sale: ${item.product.name} x${item.quantity}`,
              client_operation_id: opId,
            },
            "pending_sync"
          );
        }
        await refreshPendingOps(activeBusinessId);
        setBasket([]);
        setDiscountMajor("");
        setMpesaRef("");
        setNotes("");
        showToast("Saved offline as Pending Sync — will post automatically when connection returns.", "warning");
        return;
      }

      const opId = createOperationId();
      const res = await apiRequest(`/businesses/${activeBusinessId}/pos/checkout`, {
        method: "POST",
        headers: { "Idempotency-Key": opId },
        body: {
          items: basket.map((i) => ({
            product_id: i.product.id,
            label: i.product.name,
            quantity: i.quantity,
            unit_price_minor: Number(i.product.selling_price_minor),
          })),
          payment_method: paymentMethod,
          account_id: paymentMethod === "credit" ? null : selectedAccount?.id || null,
          customer_id: customerId || null,
          discount_minor: discountMinor,
          mpesa_reference: paymentMethod === "mpesa" ? mpesaRef.trim() || null : null,
          notes: notes.trim(),
          client_operation_id: opId,
        },
      });
      setReceipt(res);
      setBasket([]);
      setDiscountMajor("");
      setMpesaRef("");
      setNotes("");
      setSmsResult(null);
      setSmsText("");
      triggerRefresh();
      showToast(`Sale complete! ${formatMoney(res.total_minor, cur)} posted to your ledger.`);
    } catch (err) {
      showToast(err.message || "Checkout could not complete", "error");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-ink">
            {lang === "sw" ? "Uza Haraka (Kaunta POS)" : "Quick Sell Counter"}
          </h1>
          <p className="text-sm text-stone-500">
            {lang === "sw"
              ? "Gusa bidhaa, skani barcode, bandika SMS ya M-Pesa, na kamilisha mauzo kwa sekunde."
              : "Tap products, scan barcodes, paste M-Pesa SMS, and complete sales in seconds."}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={() => setSmsOpen(true)} className="btn-secondary text-xs">
            <MessageSquareText className="h-4 w-4 text-emerald-700" />
            {lang === "sw" ? "Bandika SMS ya M-Pesa" : "Paste M-Pesa SMS"}
          </button>
          <button type="button" onClick={() => setScannerOpen(true)} className="btn-secondary text-xs">
            <ScanBarcode className="h-4 w-4 text-forest" />
            {lang === "sw" ? "Skani Barcode" : "Scan Barcode"}
          </button>
        </div>
      </div>

      {/* Main Counter Split: Products Left, Basket Right */}
      <div className="grid gap-5 lg:grid-cols-12">
        {/* Product Catalog */}
        <div className="min-w-0 space-y-4 lg:col-span-7 xl:col-span-8">
          <div className="card min-w-0 p-4">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-stone-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && search.trim()) {
                    const exact = products.find(
                      (p) =>
                        (p.barcode || "").toLowerCase() === search.trim().toLowerCase() ||
                        (p.sku || "").toLowerCase() === search.trim().toLowerCase()
                    );
                    if (exact) {
                      addToBasket(exact);
                      setSearch("");
                    }
                  }
                }}
                placeholder={
                  lang === "sw"
                    ? "Tafuta bidhaa au skani barcode..."
                    : "Search item name, SKU, or scan barcode + Enter..."
                }
                className="input-field pl-9"
              />
            </div>

            <div className="mt-3 flex gap-1.5 overflow-x-auto pb-1">
              {categories.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setCategory(cat)}
                  className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                    category === cat
                      ? "bg-forest text-white shadow-sm"
                      : "bg-stone-100 text-stone-600 hover:bg-stone-200"
                  }`}
                >
                  {cat === "ALL" ? (lang === "sw" ? "Zote" : "All Items") : cat}
                </button>
              ))}
            </div>
          </div>

          {loading ? (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              {[1, 2, 3, 4, 5, 6].map((n) => (
                <div key={n} className="h-28 animate-pulse rounded-2xl bg-stone-200/70" />
              ))}
            </div>
          ) : filteredProducts.length === 0 ? (
            <div className="card p-8 text-center text-sm text-stone-500">
              No matching active products found. Add products under Inventory to sell them here.
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 sm:gap-3">
              {filteredProducts.map((p) => {
                const inCart = basket.find((i) => i.product.id === p.id)?.quantity || 0;
                const stock = Number(p.quantity_on_hand || 0);
                const out = stock <= 0 && !activeBusiness?.allow_negative_stock;
                const low = stock > 0 && stock <= Number(p.low_stock_threshold || 5);
                return (
                  <button
                    key={p.id}
                    type="button"
                    disabled={out}
                    onClick={() => addToBasket(p)}
                    className={`relative flex min-w-0 flex-col justify-between rounded-2xl border p-3 text-left transition active:scale-[0.98] sm:p-3.5 ${
                      inCart > 0
                        ? "border-forest bg-forest-soft/50 shadow-sm"
                        : out
                        ? "cursor-not-allowed border-stone-200 bg-stone-100 opacity-55"
                        : "border-stone-200/90 bg-white hover:border-forest/40 hover:shadow-card"
                    }`}
                  >
                    {inCart > 0 && (
                      <span className="absolute right-2.5 top-2.5 flex h-6 min-w-[24px] items-center justify-center rounded-full bg-forest px-1.5 text-xs font-extrabold text-white">
                        {inCart}
                      </span>
                    )}
                    <div>
                      <div className="pr-6 text-sm font-bold leading-snug text-ink line-clamp-2">{p.name}</div>
                      <div className="mt-0.5 text-[11px] text-stone-400">{p.category || "General"}</div>
                    </div>
                    <div className="mt-3 flex items-end justify-between gap-1">
                      <div className="tabular-nums text-base font-extrabold text-forest">
                        {formatMoney(p.selling_price_minor, cur)}
                      </div>
                      <span
                        className={`rounded-md px-1.5 py-0.5 text-[10px] font-bold ${
                          out
                            ? "bg-red-100 text-red-700"
                            : low
                            ? "bg-amber-100 text-amber-800"
                            : "bg-stone-100 text-stone-600"
                        }`}
                      >
                        {out ? "Out" : `${stock} left`}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Running Basket & 1-Tap Checkout */}
        <div className="min-w-0 lg:col-span-5 xl:col-span-4">
          <div className="card sticky top-20 p-4 sm:p-5">
            <div className="flex items-center justify-between border-b border-stone-100 pb-3">
              <div className="flex items-center gap-2">
                <ShoppingBag className="h-5 w-5 text-forest" />
                <h2 className="text-base font-extrabold text-ink">
                  {lang === "sw" ? "Kapu la Mteja" : "Customer Basket"}
                </h2>
              </div>
              {basket.length > 0 && (
                <button
                  type="button"
                  onClick={() => setBasket([])}
                  className="text-xs font-semibold text-red-600 hover:underline"
                >
                  Clear
                </button>
              )}
            </div>

            {basket.length === 0 ? (
              <div className="py-10 text-center text-sm text-stone-400">
                {lang === "sw"
                  ? "Gusa bidhaa kushoto kuongeza kwenye kapu."
                  : "Tap any product tile on the left to start a sale."}
              </div>
            ) : (
              <div className="mt-3 max-h-64 space-y-2 overflow-y-auto pr-1">
                {basket.map(({ product, quantity }) => (
                  <div
                    key={product.id}
                    className="flex items-center justify-between gap-2 rounded-xl bg-stone-50 px-3 py-2"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-xs font-bold text-ink">{product.name}</div>
                      <div className="tabular-nums text-[11px] text-stone-500">
                        {formatMoney(product.selling_price_minor, cur)} × {quantity}
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => updateQty(product.id, -1)}
                        className="flex h-7 w-7 items-center justify-center rounded-lg border border-stone-200 bg-white text-stone-700 hover:bg-stone-100"
                        aria-label={`Decrease ${product.name}`}
                      >
                        {quantity === 1 ? <Trash2 className="h-3.5 w-3.5 text-red-500" /> : <Minus className="h-3.5 w-3.5" />}
                      </button>
                      <span className="w-6 text-center text-xs font-extrabold tabular-nums">{quantity}</span>
                      <button
                        type="button"
                        onClick={() => updateQty(product.id, 1)}
                        className="flex h-7 w-7 items-center justify-center rounded-lg border border-stone-200 bg-white text-stone-700 hover:bg-stone-100"
                        aria-label={`Increase ${product.name}`}
                      >
                        <Plus className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div className="mt-4 border-t border-stone-100 pt-4">
              <label className="label-text">{lang === "sw" ? "Njia ya Malipo" : "Payment Method"}</label>
              <div className="grid grid-cols-2 gap-2">
                {[
                  { id: "cash", label: lang === "sw" ? "Taslimu (Cash)" : "Cash", icon: Wallet },
                  { id: "mpesa", label: "M-Pesa", icon: Smartphone },
                  { id: "credit", label: lang === "sw" ? "Mkopo (Credit)" : "Credit", icon: CreditCard },
                  { id: "bank", label: "Bank / Card", icon: CreditCard },
                ].map((opt) => {
                  const Icon = opt.icon;
                  const active = paymentMethod === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => setPaymentMethod(opt.id)}
                      className={`flex items-center justify-center gap-1.5 rounded-xl border px-3 py-2.5 text-xs font-bold transition ${
                        active
                          ? "border-forest bg-forest text-white shadow-sm"
                          : "border-stone-200 bg-white text-stone-700 hover:bg-stone-50"
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" />
                      <span>{opt.label}</span>
                    </button>
                  );
                })}
              </div>

              {paymentMethod === "mpesa" && (
                <div className="mt-3 space-y-2 rounded-xl bg-emerald-50/60 p-3">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-bold text-emerald-900">M-Pesa Code (optional)</span>
                    <button
                      type="button"
                      onClick={() => setSmsOpen(true)}
                      className="text-[11px] font-bold text-forest underline"
                    >
                      Paste SMS
                    </button>
                  </div>
                  <input
                    type="text"
                    value={mpesaRef}
                    onChange={(e) => setMpesaRef(e.target.value.toUpperCase())}
                    placeholder="e.g. SLK789XY23"
                    className="input-field py-1.5 text-xs uppercase"
                  />
                </div>
              )}

              {(paymentMethod === "credit" || customers.length > 0) && (
                <div className="mt-3">
                  <label className="label-text">
                    {paymentMethod === "credit" ? "Select Credit Customer *" : "Customer (optional)"}
                  </label>
                  <select
                    value={customerId}
                    onChange={(e) => setCustomerId(e.target.value)}
                    className="input-field py-2 text-xs"
                  >
                    <option value="">
                      {paymentMethod === "credit" ? "-- Choose customer --" : "Walk-in customer"}
                    </option>
                    {customers.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}{" "}
                        {c.outstanding_balance_minor > 0
                          ? `(Owes ${formatMoney(c.outstanding_balance_minor, cur)})`
                          : ""}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div className="mt-3 grid grid-cols-2 gap-2">
                <div>
                  <label className="label-text">Discount ({cur})</label>
                  <input
                    type="number"
                    min="0"
                    step="1"
                    value={discountMajor}
                    onChange={(e) => setDiscountMajor(e.target.value)}
                    placeholder="0"
                    className="input-field py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="label-text">Quick Note</label>
                  <input
                    type="text"
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder="Optional"
                    className="input-field py-1.5 text-xs"
                  />
                </div>
              </div>
            </div>

            <div className="mt-4 space-y-1.5 border-t border-stone-200 pt-3">
              <div className="flex justify-between text-xs text-stone-500">
                <span>Subtotal</span>
                <span className="tabular-nums font-semibold">{formatMoney(subtotalMinor, cur)}</span>
              </div>
              {discountMinor > 0 && (
                <div className="flex justify-between text-xs text-emerald-700">
                  <span>Discount</span>
                  <span className="tabular-nums font-semibold">-{formatMoney(discountMinor, cur)}</span>
                </div>
              )}
              <div className="flex items-baseline justify-between pt-1">
                <span className="text-sm font-extrabold text-ink">Total</span>
                <span className="tabular-nums text-2xl font-extrabold text-forest">
                  {formatMoney(totalMinor, cur)}
                </span>
              </div>

              <button
                type="button"
                disabled={basket.length === 0 || submitting}
                onClick={handleCheckout}
                className="btn-primary mt-3 w-full py-3.5 text-base font-extrabold"
              >
                <CheckCircle2 className="h-5 w-5" />
                {submitting
                  ? "Posting Sale..."
                  : !effectiveOnline
                  ? `Save Offline (${formatMoney(totalMinor, cur)})`
                  : lang === "sw"
                  ? `Kamilisha Mauzo (${formatMoney(totalMinor, cur)})`
                  : `Complete Sale · ${formatMoney(totalMinor, cur)}`}
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Paste M-Pesa SMS Modal */}
      <Modal
        open={smsOpen}
        onClose={() => setSmsOpen(false)}
        title="Paste Safaricom M-Pesa SMS"
        subtitle="Paste or forward any M-Pesa confirmation message — DukaPilot extracts the receipt code, amount, sender, and checks for duplicates."
      >
        <div className="space-y-3">
          <textarea
            rows={4}
            value={smsText}
            onChange={(e) => setSmsText(e.target.value)}
            placeholder="Example: SLK789XY23 Confirmed.You have received Ksh1,450.00 from JOHN KAMAU 0712345678 on 12/3/26 at 10:15 AM."
            className="input-field text-xs"
          />
          {smsResult && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3 text-xs text-emerald-950 space-y-1">
              <div className="font-bold">
                Code: {smsResult.mpesa_receipt || "N/A"} · Amount: {formatMoney(smsResult.amount_minor, cur)}
              </div>
              <div>
                Party: {smsResult.counterparty_name || "Unknown"} ({smsResult.phone_number || "No phone"}) · Direction:{" "}
                <span className="font-semibold">{smsResult.direction}</span>
              </div>
              {smsResult.duplicate_receipt_warning && (
                <div className="font-bold text-red-700">Warning: This M-Pesa receipt already exists in your ledger!</div>
              )}
            </div>
          )}
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setSmsOpen(false)} className="btn-secondary text-xs">
              Done
            </button>
            <button
              type="button"
              disabled={!smsText.trim() || smsParsing}
              onClick={handleParseMpesaSms}
              className="btn-primary text-xs"
            >
              {smsParsing ? "Reading SMS..." : "Parse & Fill"}
            </button>
          </div>
        </div>
      </Modal>

      {/* Camera Barcode Scanner Modal */}
      <Modal
        open={scannerOpen}
        onClose={() => setScannerOpen(false)}
        title="Barcode Scanner"
        subtitle="Use your phone camera or type/scan with a USB barcode gun."
      >
        <div className="space-y-4">
          <div className="relative overflow-hidden rounded-2xl bg-stone-900 aspect-video flex items-center justify-center">
            <video ref={videoRef} playsInline muted className="h-full w-full object-cover" />
            <div className="pointer-events-none absolute inset-x-8 top-1/2 h-0.5 -translate-y-1/2 bg-emerald-400/80 shadow" />
          </div>
          <p className="flex items-center gap-2 text-xs text-stone-600">
            <Camera className="h-4 w-4 shrink-0 text-forest" />
            <span>{scannerStatus}</span>
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleBarcodeLookup(manualBarcode);
            }}
            className="flex gap-2"
          >
            <input
              type="text"
              value={manualBarcode}
              onChange={(e) => setManualBarcode(e.target.value)}
              placeholder="Enter or scan SKU / Barcode..."
              className="input-field flex-1 text-sm"
              autoFocus
            />
            <button type="submit" className="btn-primary">
              Add Item
            </button>
          </form>
        </div>
      </Modal>

      {/* Post-Checkout Receipt Modal */}
      <Modal
        open={Boolean(receipt)}
        onClose={() => setReceipt(null)}
        title="Sale Recorded & Balanced"
        subtitle={`Ref ${receipt?.basket_reference || ""} · ${receipt?.payment_method?.toUpperCase() || ""}`}
      >
        {receipt && (
          <div className="space-y-4">
            <div className="rounded-2xl border border-stone-200 bg-stone-50 p-4 font-mono text-xs text-ink">
              <div className="text-center font-bold uppercase">{activeBusiness?.name}</div>
              <div className="text-center text-[11px] text-stone-500">
                Ref #{receipt.basket_reference} · {receipt.items?.length} item(s)
              </div>
              <div className="my-3 border-t border-dashed border-stone-300" />
              <div className="space-y-1.5">
                {receipt.items?.map((line, idx) => (
                  <div key={idx} className="flex justify-between gap-2">
                    <span className="truncate">
                      {line.item_name} × {line.quantity}
                    </span>
                    <span className="tabular-nums font-semibold">{formatMoney(line.line_total_minor, cur)}</span>
                  </div>
                ))}
              </div>
              {receipt.discount_minor > 0 && (
                <div className="mt-2 flex justify-between text-emerald-700">
                  <span>Discount</span>
                  <span className="tabular-nums">-{formatMoney(receipt.discount_minor, cur)}</span>
                </div>
              )}
              <div className="my-3 border-t border-dashed border-stone-300" />
              <div className="flex justify-between text-sm font-extrabold">
                <span>TOTAL ({receipt.payment_method?.toUpperCase()})</span>
                <span className="tabular-nums">{formatMoney(receipt.total_minor, cur)}</span>
              </div>
            </div>

            <div className="flex flex-wrap justify-end gap-2">
              <button type="button" onClick={() => window.print()} className="btn-secondary text-xs">
                <Printer className="h-4 w-4" />
                Print Receipt
              </button>
              {receipt.whatsapp_receipt_url && (
                <a
                  href={receipt.whatsapp_receipt_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-primary text-xs"
                >
                  <Share2 className="h-4 w-4" />
                  Share on WhatsApp
                </a>
              )}
              <button type="button" onClick={() => setReceipt(null)} className="btn-secondary text-xs">
                <X className="h-4 w-4" />
                Next Customer
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
