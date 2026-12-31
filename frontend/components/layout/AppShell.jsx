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

  async function handleCreateNewShop(e) {
    e.preventDefault();
    if (!shopName.trim()) return;
    setCreatingShop(true);
    try {
      const created = await apiRequest("/businesses", {
        method: "POST",
        body: { name: shopName.trim(), location: shopLocation.trim(), currency: shopCurrency },
      });
      await loadSession();
      selectBusiness(created.id);
      setShopName("");
      setNewShopOpen(false);
      showToast(`Created '${created.name}' with ready-to-use Cash, M-Pesa & Bank accounts.`);
    } catch (err) {
      showToast(err.message || "Could not create shop", "error");
    } finally {
      setCreatingShop(false);
    }
  }

  async function handleSignOut() {
    await signOut();
    router.push("/");
  }

  async function handleResetDemo() {
    setResettingDemo(true);
    try {
      const res = await apiRequest("/auth/demo-reset", { method: "POST" });
      await loadSession();
      if (res?.business_id) selectBusiness(res.business_id);
      triggerRefresh();
      showToast("Demo shop reset cleanly to fresh starting balances.");
    } catch (err) {
      showToast(err.message || "Could not reset demo shop", "error");
    } finally {
      setResettingDemo(false);
    }
  }

  const renderSidebarLinks = (onNavigate) => (
    <div className="flex flex-1 flex-col justify-between overflow-y-auto px-3 py-4">
      <div className="space-y-6">
        {/* Multi-Shop Business Switcher */}
        <div className="px-1">
          <div className="mb-1.5 flex items-center justify-between">
            <span className="text-[11px] font-bold uppercase tracking-wider text-stone-400">
              {lang === "sw" ? "Duka Linalotumika" : "Active Shop"}
            </span>
            <button
              type="button"
              onClick={() => setNewShopOpen(true)}
              className="text-[11px] font-semibold text-forest hover:underline"
            >
              + {lang === "sw" ? "Duka Jipya" : "Add Shop"}
            </button>
          </div>
          {businesses.length > 0 ? (
            <select
              value={activeBusinessId}
              onChange={(e) => selectBusiness(e.target.value)}
              className="w-full rounded-xl border border-stone-200 bg-paper px-3 py-2 text-sm font-semibold text-ink focus:border-forest focus:outline-none"
            >
              {businesses.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name} ({b.currency})
                </option>
              ))}
            </select>
          ) : (
            <Link href="/onboarding" className="btn-primary w-full text-xs">
              Set Up First Shop
            </Link>
          )}
          {activeBusiness && (
            <div className="mt-1.5 flex items-center justify-between px-1 text-[11px] text-stone-500">
              <span className="truncate">{activeBusiness.location}</span>
              <span className="rounded-md bg-stone-100 px-1.5 py-0.5 font-semibold capitalize text-stone-700">
                {activeBusiness.role}
              </span>
            </div>
          )}
        </div>

        {/* Navigation Groups */}
        {navGroups.map((group) => (
          <div key={group.label}>
            <div className="mb-1.5 px-3 text-[11px] font-bold uppercase tracking-wider text-stone-400">
              {group.label}
            </div>
            <nav className="space-y-0.5">
              {group.items.map((item) => {
                const Icon = item.icon;
                const active = item.href === "/app" ? pathname === "/app" : pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={onNavigate}
                    className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                      active
                        ? "bg-forest text-white shadow-sm"
                        : "text-stone-700 hover:bg-stone-100 hover:text-ink"
                    }`}
                  >
                    <Icon className={`h-4 w-4 shrink-0 ${active ? "text-emerald-200" : "text-stone-500"}`} />
                    <span className="truncate">{item.label}</span>
                  </Link>
                );
              })}
            </nav>
          </div>
        ))}
      </div>

