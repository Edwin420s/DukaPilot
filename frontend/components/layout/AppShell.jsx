"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  BarChart3,
  Bell,
  Building2,
  CheckCircle2,
  CreditCard,
  FileSpreadsheet,
  Globe,
  Home,
  Lightbulb,
  LogOut,
  Menu,
  Package,
  Plus,
  Receipt,
  RefreshCw,
  Settings,
  ShieldCheck,
  Truck,
  Users,
  UserCheck,
  Wallet,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { useApp } from "@/lib/authContext";
import QuickRecordModal from "@/components/ui/QuickRecordModal";
import Modal from "@/components/ui/Modal";
import { apiRequest } from "@/lib/api";

export default function AppShell({ children }) {
  const {
    user,
    businesses,
    activeBusiness,
    activeBusinessId,
    loadingAuth,
    lang,
    setLang,
    t,
    effectiveOnline,
    simulateOffline,
    setSimulateOffline,
    pendingOps,
    syncing,
    syncOfflineNow,
    selectBusiness,
    signOut,
    openQuickRecord,
    loadSession,
    triggerRefresh,
    toast,
    showToast,
  } = useApp();

  const pathname = usePathname();
  const router = useRouter();
  const [mobileMenu, setMobileMenu] = useState(false);
  const [syncMenuOpen, setSyncMenuOpen] = useState(false);
  const [newShopOpen, setNewShopOpen] = useState(false);
  const [shopName, setShopName] = useState("");
  const [shopLocation, setShopLocation] = useState("Nairobi, Kenya");
  const [shopCurrency, setShopCurrency] = useState("KES");
  const [creatingShop, setCreatingShop] = useState(false);
  const [resettingDemo, setResettingDemo] = useState(false);

  useEffect(() => {
    if (!loadingAuth && !user) {
      router.replace("/login");
    } else if (!loadingAuth && user && businesses.length === 0 && !user.is_platform_admin && pathname !== "/onboarding") {
      router.replace("/onboarding");
    }
  }, [loadingAuth, user, businesses, pathname, router]);

  if (loadingAuth) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper">
        <div className="flex flex-col items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-forest text-lg font-extrabold text-white animate-pulse">
            D
          </div>
          <p className="text-sm font-medium text-stone-500">Loading your shop workspace...</p>
        </div>
      </div>
    );
  }

  if (!user) return null;

  const navGroups = [
    {
      label: lang === "sw" ? "Biashara Yangu" : "Daily Operations",
      items: [
        { href: "/app", label: t("nav.overview"), icon: Home },
        { href: "/app/money", label: t("nav.money"), icon: Wallet },
        { href: "/app/transactions", label: t("nav.transactions"), icon: Receipt },
        { href: "/app/customers", label: t("nav.customers"), icon: Users },
        { href: "/app/suppliers", label: t("nav.suppliers"), icon: Truck },
        { href: "/app/inventory", label: t("nav.inventory"), icon: Package },
        { href: "/app/expenses", label: t("nav.expenses"), icon: CreditCard },
      ],
    },
    {
      label: lang === "sw" ? "Maarifa na Ripoti" : "Insights & Reports",
      items: [
        { href: "/app/analytics", label: t("nav.analytics"), icon: BarChart3 },
        { href: "/app/assistant", label: t("nav.assistant"), icon: Lightbulb },
        { href: "/app/reports", label: t("nav.reports"), icon: FileSpreadsheet },
        { href: "/app/notifications", label: t("nav.notifications"), icon: Bell },
      ],
    },
    {
      label: lang === "sw" ? "Duka na Timu" : "Shop & Governance",
      items: [
        { href: "/app/team", label: t("nav.team"), icon: UserCheck },
        { href: "/app/billing", label: t("nav.billing"), icon: Building2 },
        { href: "/app/settings", label: t("nav.settings"), icon: Settings },
        ...(user.is_platform_admin ? [{ href: "/app/admin", label: t("nav.admin"), icon: ShieldCheck }] : []),
      ],
    },
  ];

  const pendingCount = pendingOps.filter((o) => o.status === "pending_sync" || o.status === "conflict").length;

