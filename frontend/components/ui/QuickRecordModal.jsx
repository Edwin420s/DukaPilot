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

