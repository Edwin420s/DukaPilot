"use client";

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { SlidersHorizontal } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import { formatMoney, parseMajorToMinor } from "@/lib/money";
import StatusBadge from "@/components/ui/StatusBadge";

export default function AnalyticsPage() {
  const { activeBusiness, activeBusinessId, refreshTick, triggerRefresh, showToast } = useApp();
  const [cashFlow, setCashFlow] = useState(null);
  const [profit, setProfit] = useState(null);
  const [wc, setWc] = useState(null);
  const [credit, setCredit] = useState(null);
  const [days, setDays] = useState(14);
  const [savingPolicy, setSavingPolicy] = useState(false);

  const [policyForm, setPolicyForm] = useState({
    awc_receivable_eligibility_pct: 50,
    awc_payable_window_days: 7,
    awc_protected_reserve_pct: 10,
    awc_protected_reserve_major: "0",
  });

  useEffect(() => {
    if (!activeBusinessId) return;
    let alive = true;
    async function load() {
      const [cf, pr, w, cr] = await Promise.all([
        apiRequest(`/businesses/${activeBusinessId}/analytics/cash-flow?days=${days}`),
        apiRequest(`/businesses/${activeBusinessId}/analytics/profitability`),
        apiRequest(`/businesses/${activeBusinessId}/analytics/working-capital`),
        apiRequest(`/businesses/${activeBusinessId}/analytics/credit-risk`),
      ]);
      if (!alive) return;
      setCashFlow(cf);
      setProfit(pr);
      setWc(w);
      setCredit(cr);
      if (w?.policy) {
        setPolicyForm({
          awc_receivable_eligibility_pct: w.policy.receivable_eligibility_pct,
          awc_payable_window_days: w.policy.payable_window_days,
          awc_protected_reserve_pct: w.policy.protected_reserve_pct,
          awc_protected_reserve_major: String((w.policy.protected_reserve_minor || 0) / 100),
        });
      }
    }
    load();
    return () => { alive = false; };
  }, [activeBusinessId, days, refreshTick]);

  const curr = activeBusiness?.currency || "KES";

  const chartData = (cashFlow?.series || []).map((pt) => ({
    label: pt.label,
    "Money In": Math.round(pt.inflow_minor / 100),
    "Money Spent": Math.round(pt.outflow_minor / 100),
    "Personal Withdrawals": Math.round(pt.withdrawals_minor / 100),
  }));

  const agingData = credit
    ? [
        { bucket: "On Time", amount: Math.round(credit.aging_buckets_minor.current / 100) },
        { bucket: "1–7d Overdue", amount: Math.round(credit.aging_buckets_minor.overdue_1_7 / 100) },
        { bucket: "8–30d Overdue", amount: Math.round(credit.aging_buckets_minor.overdue_8_30 / 100) },
        { bucket: "31+d Overdue", amount: Math.round(credit.aging_buckets_minor.overdue_31_plus / 100) },
      ]
    : [];

