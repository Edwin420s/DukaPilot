"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight, CheckCircle2, Package, Store, Wallet } from "lucide-react";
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

  // Step 2: Opening Cash & M-Pesa balances
  const [openingCash, setOpeningCash] = useState("");
  const [openingMpesa, setOpeningMpesa] = useState("");
  const [openingBank, setOpeningBank] = useState("");

  // Step 3: Optional first product
  const [prod, setProd] = useState({ name: "", unit: "pcs", purchase_cost: "", selling_price: "", quantity: "10" });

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
      setStep(3);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

