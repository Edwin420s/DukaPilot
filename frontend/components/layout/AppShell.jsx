"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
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
  MoonStar,
  Package,
  Plus,
  Receipt,
  RefreshCw,
  Settings,
  ShieldCheck,
  ShoppingBag,
  Trash2,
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
import { formatMoney } from "@/lib/money";

export default function AppShell({ children }) {
  const {
    user,
    businesses,
    activeBusiness,
    activeBusinessId,
    loadingAuth,
    lang,
    setLang,
    dataSaver,
    setDataSaver,
    largeText,
    setLargeText,
    t,
    effectiveOnline,
    simulateOffline,
    setSimulateOffline,
    pendingOps,
    retryOfflineOperation,
    discardOfflineOperation,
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
  const [conflictModalOpen, setConflictModalOpen] = useState(false);
  const [editingOpId, setEditingOpId] = useState("");
  const [editAmountMajor, setEditAmountMajor] = useState("");
  const [editDescription, setEditDescription] = useState("");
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
        { href: "/app/sell", label: t("nav.sell"), icon: ShoppingBag },
        { href: "/app/close-day", label: t("nav.closeDay"), icon: MoonStar },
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

  const pendingCount = pendingOps.filter(
    (o) => o.status === "pending_sync" || o.status === "conflict" || o.status === "rejected"
  ).length;
  const conflictCount = pendingOps.filter((o) => o.status === "conflict" || o.status === "rejected").length;

  function startEditOfflineOp(op) {
    setEditingOpId(op.client_operation_id);
    setEditAmountMajor(String(Number(op.payload?.amount_minor || 0) / 100));
    setEditDescription(op.payload?.description || "");
  }

  async function saveAndRetryOp(op) {
    const parsedMinor = Math.round(Number(editAmountMajor || 0) * 100);
    if (!Number.isFinite(parsedMinor) || parsedMinor <= 0) {
      showToast("Enter a valid amount above 0.", "error");
      return;
    }
    const updatedPayload = {
      ...op.payload,
      amount_minor: parsedMinor,
      description: editDescription.trim() || op.payload?.description || "Offline transaction",
    };
    await retryOfflineOperation(op, updatedPayload);
    setEditingOpId("");
    showToast("Updated offline item — queued for sync.");
    if (effectiveOnline) {
      await syncOfflineNow();
    }
  }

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

      {/* User profile footer */}
      <div className="mt-6 border-t border-stone-200 pt-4">
        <div className="flex items-center justify-between gap-2 px-2">
          <div className="min-w-0">
            <div className="truncate text-sm font-semibold text-ink">{user.full_name}</div>
            <div className="truncate text-xs text-stone-500">{user.email}</div>
          </div>
          <button
            type="button"
            onClick={handleSignOut}
            className="rounded-lg p-2 text-stone-500 hover:bg-red-50 hover:text-red-700"
            title={t("actions.signOut")}
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-paper text-ink">
      {/* Desktop Calm Sidebar */}
      <aside className="no-print hidden w-64 shrink-0 flex-col border-r border-stone-200/80 bg-white lg:flex">
        <div className="flex items-center gap-2.5 border-b border-stone-200/80 px-5 py-4">
          <Link href="/app" className="flex items-center gap-2.5">
            <span className="hero-emerald flex h-9 w-9 items-center justify-center rounded-xl text-base font-extrabold text-white shadow-sm">
              D
            </span>
            <div>
              <div className="text-base font-extrabold leading-none tracking-tight text-ink">DukaPilot</div>
              <div className="text-[11px] font-medium text-stone-500">{t("brandTagline")}</div>
            </div>
          </Link>
        </div>
        {renderSidebarLinks(undefined)}
      </aside>

      {/* Mobile Slide-Over Drawer */}
      {mobileMenu && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-ink/40" onClick={() => setMobileMenu(false)} />
          <aside className="relative z-10 flex w-72 max-w-[85vw] flex-col bg-white shadow-soft">
            <div className="flex items-center justify-between border-b border-stone-200 px-5 py-4">
              <div className="flex items-center gap-2">
                <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-forest text-sm font-extrabold text-white">
                  D
                </span>
                <span className="font-extrabold text-ink">DukaPilot</span>
              </div>
              <button type="button" onClick={() => setMobileMenu(false)} className="rounded-lg p-1.5 text-stone-500">
                <X className="h-5 w-5" />
              </button>
            </div>
            {renderSidebarLinks(() => setMobileMenu(false))}
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Bar */}
        <header className="no-print sticky top-0 z-30 flex items-center justify-between gap-2 border-b border-stone-200 bg-white/95 px-3 py-3 backdrop-blur sm:gap-3 sm:px-6">
          <div className="flex min-w-0 flex-1 items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => setMobileMenu(true)}
              className="shrink-0 rounded-xl p-2 text-stone-700 hover:bg-stone-100 lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-bold text-ink sm:text-base">
                {activeBusiness ? activeBusiness.name : "DukaPilot"}
              </div>
              <div className="hidden text-xs text-stone-500 sm:block">
                {activeBusiness ? `${activeBusiness.business_type} · ${activeBusiness.location}` : "Workspace"}
              </div>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
            {/* Offline & Sync Status Control */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setSyncMenuOpen((v) => !v)}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                  !effectiveOnline
                    ? "border-amber-300 bg-amber-50 text-amber-900"
                    : pendingCount > 0
                    ? "border-amber-300 bg-amber-50 text-amber-900"
                    : "border-emerald-200 bg-emerald-50/70 text-emerald-800"
                }`}
              >
                {effectiveOnline ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
                <span className="hidden sm:inline">
                  {!effectiveOnline
                    ? t("status.offline")
                    : pendingCount > 0
                    ? `${pendingCount} ${t("status.pendingSync")}`
                    : t("status.online")}
                </span>
                {pendingCount > 0 && (
                  <span className="rounded-full bg-amber-600 px-1.5 py-0.2 text-[10px] font-bold text-white">
                    {pendingCount}
                  </span>
                )}
              </button>

              {syncMenuOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-2xl border border-stone-200 bg-white p-4 shadow-soft z-50">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-wide text-stone-500">
                      {lang === "sw" ? "Mtandao na Muonekano" : "Sync & Field Display"}
                    </span>
                    <button type="button" onClick={() => setSyncMenuOpen(false)} className="text-stone-400 hover:text-ink">
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-stone-600">
                    {effectiveOnline
                      ? "Connected. Transactions post directly to your ledger and are cached locally."
                      : "Offline mode active. New entries are saved on this device as Pending Sync until connection returns."}
                  </p>
                  <div className="mt-3 space-y-2">
                    <div className="flex items-center justify-between rounded-xl bg-stone-50 px-3 py-2">
                      <span className="text-xs font-semibold text-stone-700">Simulate Offline Mode</span>
                      <button
                        type="button"
                        onClick={() => setSimulateOffline((v) => !v)}
                        className={`h-6 w-11 rounded-full transition ${simulateOffline ? "bg-amber-600" : "bg-stone-300"} p-0.5`}
                        aria-label="Toggle Simulate Offline Mode"
                      >
                        <span
                          className={`block h-5 w-5 rounded-full bg-white shadow transition-transform ${
                            simulateOffline ? "translate-x-5" : "translate-x-0"
                          }`}
                        />
                      </button>
                    </div>
                    <div className="flex items-center justify-between rounded-xl bg-stone-50 px-3 py-2">
                      <div>
                        <div className="text-xs font-semibold text-stone-700">Data-Saver Mode</div>
                        <div className="text-[10px] text-stone-500">Lighter UI for weak connections</div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setDataSaver(!dataSaver)}
                        className={`h-6 w-11 rounded-full transition ${dataSaver ? "bg-forest" : "bg-stone-300"} p-0.5`}
                        aria-label="Toggle Data Saver Mode"
                      >
                        <span
                          className={`block h-5 w-5 rounded-full bg-white shadow transition-transform ${
                            dataSaver ? "translate-x-5" : "translate-x-0"
                          }`}
                        />
                      </button>
                    </div>
                    <div className="flex items-center justify-between rounded-xl bg-stone-50 px-3 py-2">
                      <div>
                        <div className="text-xs font-semibold text-stone-700">Large Text</div>
                        <div className="text-[10px] text-stone-500">Easier reading at the counter</div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setLargeText(!largeText)}
                        className={`h-6 w-11 rounded-full transition ${largeText ? "bg-forest" : "bg-stone-300"} p-0.5`}
                        aria-label="Toggle Large Text"
                      >
                        <span
                          className={`block h-5 w-5 rounded-full bg-white shadow transition-transform ${
                            largeText ? "translate-x-5" : "translate-x-0"
                          }`}
                        />
                      </button>
                    </div>
                  </div>
                  <div className="mt-3 flex flex-col gap-2">
                    {pendingCount > 0 && effectiveOnline && (
                      <button
                        type="button"
                        onClick={() => {
                          syncOfflineNow();
                          setSyncMenuOpen(false);
                        }}
                        disabled={syncing}
                        className="btn-primary w-full text-xs"
                      >
                        <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
                        {syncing ? "Syncing..." : `${t("actions.syncNow")} (${pendingCount})`}
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => {
                        setSyncMenuOpen(false);
                        setConflictModalOpen(true);
                      }}
                      className={`btn-secondary w-full text-xs ${conflictCount > 0 ? "border-amber-300 bg-amber-50 text-amber-900" : ""}`}
                    >
                      <AlertTriangle className="h-3.5 w-3.5" />
                      {conflictCount > 0
                        ? `Resolve ${conflictCount} Sync Conflict(s)`
                        : `Inspect Offline Queue (${pendingOps.length})`}
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Language Switcher EN / SW */}
            <button
              type="button"
              onClick={() => setLang(lang === "en" ? "sw" : "en")}
              className="inline-flex items-center gap-1 rounded-xl border border-stone-200 bg-white px-2.5 py-1.5 text-xs font-bold text-stone-700 hover:bg-stone-50"
              title="Switch English / Kiswahili"
            >
              <Globe className="h-3.5 w-3.5 text-forest" />
              <span>{lang === "en" ? "EN" : "SW"}</span>
            </button>

            {/* Primary Record Action (hidden on xs since Mobile Bottom Nav has centered + CTA) */}
            {activeBusiness && activeBusiness.role !== "viewer" && (
              <button type="button" onClick={() => openQuickRecord("cash_sale")} className="btn-primary hidden sm:inline-flex">
                <Plus className="h-4 w-4" />
                <span>{t("actions.record")}</span>
              </button>
            )}
          </div>
        </header>

        {/* Clearly Labelled Demo Banner */}
        {activeBusiness?.is_demo && (
          <div className="no-print border-b border-emerald-200/80 bg-forest-soft px-4 py-2 text-xs text-forest sm:px-6">
            <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2">
              <span className="font-medium">{t("dashboard.demoNotice")}</span>
              <div className="flex items-center gap-4">
                <button
                  type="button"
                  onClick={handleResetDemo}
                  disabled={resettingDemo}
                  className="inline-flex items-center gap-1 font-bold hover:text-forest-dark disabled:opacity-60"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${resettingDemo ? "animate-spin" : ""}`} />
                  {resettingDemo ? "Resetting Demo..." : "Reset Demo Data"}
                </button>
                <button
                  type="button"
                  onClick={() => setNewShopOpen(true)}
                  className="font-bold underline underline-offset-2 hover:text-forest-dark"
                >
                  + Create Your Own Real Shop
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Toast Notification */}
        {toast && (
          <div className="no-print fixed bottom-20 right-4 z-50 max-w-sm lg:bottom-6">
            <div
              className={`flex items-center gap-2.5 rounded-2xl border px-4 py-3 text-sm font-medium shadow-soft ${
                toast.tone === "error"
                  ? "border-red-200 bg-red-50 text-red-800"
                  : toast.tone === "warning"
                  ? "border-amber-200 bg-amber-50 text-amber-900"
                  : "border-emerald-200 bg-emerald-50 text-emerald-900"
              }`}
            >
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>{toast.message}</span>
            </div>
          </div>
        )}

        {/* Page Body */}
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 pb-24 sm:px-6 lg:pb-10">{children}</main>
      </div>

      {/* Mobile Bottom Navigation Bar (Large Touch Targets!) */}
      <nav className="no-print fixed bottom-0 left-0 right-0 z-30 flex items-center justify-around border-t border-stone-200 bg-white px-2 py-2 lg:hidden">
        <Link
          href="/app"
          className={`flex flex-col items-center gap-0.5 rounded-xl px-2.5 py-1 text-[11px] font-semibold ${
            pathname === "/app" ? "text-forest" : "text-stone-500"
          }`}
        >
          <Home className="h-5 w-5" />
          <span>{lang === "sw" ? "Leo" : "Today"}</span>
        </Link>
        <Link
          href="/app/sell"
          className={`flex flex-col items-center gap-0.5 rounded-xl px-2.5 py-1 text-[11px] font-semibold ${
            pathname.startsWith("/app/sell") ? "text-forest" : "text-stone-500"
          }`}
        >
          <ShoppingBag className="h-5 w-5" />
          <span>{lang === "sw" ? "Uza" : "Sell"}</span>
        </Link>
        {activeBusiness && activeBusiness.role !== "viewer" && (
          <button
            type="button"
            onClick={() => openQuickRecord("cash_sale")}
            className="-mt-6 flex h-12 w-12 items-center justify-center rounded-2xl bg-forest text-white shadow-lg"
            aria-label="Record Transaction"
          >
            <Plus className="h-6 w-6" />
          </button>
        )}
        <Link
          href="/app/customers"
          className={`flex flex-col items-center gap-0.5 rounded-xl px-2.5 py-1 text-[11px] font-semibold ${
            pathname.startsWith("/app/customers") ? "text-forest" : "text-stone-500"
          }`}
        >
          <Users className="h-5 w-5" />
          <span>{lang === "sw" ? "Madeni" : "Credit"}</span>
        </Link>
        <Link
          href="/app/close-day"
          className={`flex flex-col items-center gap-0.5 rounded-xl px-2.5 py-1 text-[11px] font-semibold ${
            pathname.startsWith("/app/close-day") ? "text-forest" : "text-stone-500"
          }`}
        >
          <MoonStar className="h-5 w-5" />
          <span>{lang === "sw" ? "Funga" : "Close"}</span>
        </Link>
      </nav>

      {/* Global Quick Record Modal */}
      <QuickRecordModal />

      {/* Offline Queue & Conflict Resolution Modal */}
      <Modal
        open={conflictModalOpen}
        onClose={() => {
          setConflictModalOpen(false);
          setEditingOpId("");
        }}
        title={lang === "sw" ? "Foleni ya Nje ya Mtandao na Marekebisho" : "Offline Queue & Conflict Resolver"}
        subtitle="Review saved offline entries, edit any item rejected by the ledger (e.g. out-of-stock or wrong amount), retry sync, or discard safely."
      >
        {pendingOps.length === 0 ? (
          <div className="rounded-xl bg-emerald-50/70 p-5 text-center text-sm text-emerald-900">
            <CheckCircle2 className="mx-auto mb-2 h-6 w-6 text-emerald-700" />
            All caught up — zero pending or conflicted offline entries on this device.
          </div>
        ) : (
          <div className="space-y-3">
            {pendingOps.map((op) => {
              const isEditing = editingOpId === op.client_operation_id;
              const isProblem = op.status === "conflict" || op.status === "rejected";
              return (
                <div
                  key={op.client_operation_id}
                  className={`rounded-xl border p-3.5 ${
                    isProblem ? "border-amber-300 bg-amber-50/50" : "border-stone-200 bg-stone-50/60"
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-bold uppercase tracking-wide text-stone-700">
                          {op.payload?.tx_type?.replaceAll("_", " ") || op.operation_type}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                            isProblem ? "bg-amber-200 text-amber-900" : "bg-stone-200 text-stone-700"
                          }`}
                        >
                          {op.status}
                        </span>
                      </div>
                      <div className="mt-1 text-sm font-semibold text-ink">
                        {op.payload?.description || "Offline entry"} —{" "}
                        <span className="tabular-nums">
                          {formatMoney(op.payload?.amount_minor || 0, activeBusiness?.currency)}
                        </span>
                      </div>
                      {op.error_message && (
                        <p className="mt-1 text-xs font-medium text-red-700">Reason: {op.error_message}</p>
                      )}
                    </div>
                    <div className="flex items-center gap-1.5">
                      {!isEditing && (
                        <button
                          type="button"
                          onClick={() => startEditOfflineOp(op)}
                          className="rounded-lg border border-stone-200 bg-white px-2.5 py-1 text-xs font-semibold text-ink hover:bg-stone-50"
                        >
                          Edit &amp; Retry
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => discardOfflineOperation(op.client_operation_id)}
                        className="rounded-lg border border-red-200 bg-white p-1.5 text-red-600 hover:bg-red-50"
                        title="Discard offline entry"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  {isEditing && (
                    <div className="mt-3 space-y-2 border-t border-stone-200 pt-3">
                      <div className="grid gap-2 sm:grid-cols-2">
                        <div>
                          <label className="label-text">Amount ({activeBusiness?.currency || "KES"})</label>
                          <input
                            type="number"
                            step="0.01"
                            value={editAmountMajor}
                            onChange={(e) => setEditAmountMajor(e.target.value)}
                            className="input-field py-1.5 text-xs"
                          />
                        </div>
                        <div>
                          <label className="label-text">Description</label>
                          <input
                            type="text"
                            value={editDescription}
                            onChange={(e) => setEditDescription(e.target.value)}
                            className="input-field py-1.5 text-xs"
                          />
                        </div>
                      </div>
                      <div className="flex justify-end gap-2">
                        <button type="button" onClick={() => setEditingOpId("")} className="btn-secondary py-1.5 text-xs">
                          Cancel
                        </button>
                        <button type="button" onClick={() => saveAndRetryOp(op)} className="btn-primary py-1.5 text-xs">
                          <RefreshCw className="h-3.5 w-3.5" />
                          Save &amp; Retry Sync
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
            {effectiveOnline && pendingOps.some((o) => o.status === "pending_sync") && (
              <button
                type="button"
                onClick={async () => {
                  await syncOfflineNow();
                }}
                disabled={syncing}
                className="btn-primary w-full text-xs"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
                {syncing ? "Syncing..." : "Sync All Pending Now"}
              </button>
            )}
          </div>
        )}
      </Modal>

      {/* Create New Shop Modal */}
      <Modal
        open={newShopOpen}
        onClose={() => setNewShopOpen(false)}
        title="Add a New Shop"
        subtitle="Each shop has completely isolated money accounts, stock, customers, and reports."
      >
        <form onSubmit={handleCreateNewShop} className="space-y-4">
          <div>
            <label className="label-text">Shop / Business Name</label>
            <input
              type="text"
              required
              value={shopName}
              onChange={(e) => setShopName(e.target.value)}
              placeholder="e.g. Westlands Corner Minimart"
              className="input-field"
            />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Location</label>
              <input
                type="text"
                value={shopLocation}
                onChange={(e) => setShopLocation(e.target.value)}
                className="input-field"
              />
            </div>
            <div>
              <label className="label-text">Currency</label>
              <select value={shopCurrency} onChange={(e) => setShopCurrency(e.target.value)} className="input-field">
                <option value="KES">KES — Kenyan Shilling</option>
                <option value="UGX">UGX — Ugandan Shilling</option>
                <option value="TZS">TZS — Tanzanian Shilling</option>
                <option value="RWF">RWF — Rwandan Franc</option>
                <option value="USD">USD — US Dollar</option>
              </select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setNewShopOpen(false)} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={creatingShop} className="btn-primary">
              {creatingShop ? "Creating..." : "Create Shop"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
