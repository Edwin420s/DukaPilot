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

