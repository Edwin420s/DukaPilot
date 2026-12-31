"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  HandCoins,
  PackageCheck,
  ShieldCheck,
  Smartphone,
  Split,
  Wallet,
} from "lucide-react";
import PublicNavbar from "@/components/layout/PublicNavbar";
import PublicFooter from "@/components/layout/PublicFooter";
import { useApp } from "@/lib/authContext";
import { apiRequest } from "@/lib/api";
import { formatMoney } from "@/lib/money";

const PILLARS = [
  {
    icon: Wallet,
    title: "Know what is safe to spend on stock",
    desc: "Stop guessing at the wholesaler. DukaPilot subtracts upcoming supplier bills and a safety reserve from your cash and M-Pesa so you know your real restocking budget.",
  },
  {
    icon: Split,
    title: "Separate shop money from home spending",
    desc: "Record personal withdrawals separately from rent, power, and wages. Your shop profit stays honest even when family needs come out of the drawer.",
  },
  {
    icon: HandCoins,
    title: "Collect customer credit faster",
    desc: "Track every credit sale, partial repayment, and overdue balance in one clear customer book — with printable statements and friendly payment reminders.",
  },
  {
    icon: PackageCheck,
    title: "Spot slow stock and low shelves early",
    desc: "See which products bring the highest profit, which items are about to run out, and how much cash is tied up in stock that isn't moving.",
  },
];

const ROUTINE = [
  {
    step: "01",
    when: "During the day",
    title: "Record in 5 seconds — even on weak internet",
    desc: "Tap to log cash sales, M-Pesa receipts, expenses, or credit sales on any smartphone. Keep your existing notebook or till if you prefer.",
  },
  {
    step: "02",
    when: "At shop close",
    title: "1-minute cash & M-Pesa count check",
    desc: "Enter what is physically in your cash box and M-Pesa till. DukaPilot instantly flags any missing shillings before leaks add up.",
  },
  {
    step: "03",
    when: "Before restocking",
    title: "Get a clear action plan for tomorrow",
    desc: "See your exact safe restocking budget, overdue customers to remind, supplier bills due this week, and which wholesaler gives the best price.",
  },
];

export default function HomePage() {
  const { demoSignIn } = useApp();
  const router = useRouter();
  const [openingDemo, setOpeningDemo] = useState(false);
  const [snapshot, setSnapshot] = useState(null);
  const [loadingSnapshot, setLoadingSnapshot] = useState(true);

  useEffect(() => {
    let alive = true;
    apiRequest("/public/demo-snapshot")
      .then((data) => {
        if (alive) setSnapshot(data);
      })
      .catch(() => {
        if (alive) setSnapshot(null);
      })
      .finally(() => {
        if (alive) setLoadingSnapshot(false);
      });
    return () => {
      alive = false;
    };
  }, []);

