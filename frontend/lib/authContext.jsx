"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, setStoredToken } from "./api";
import { getTranslation } from "./i18n";
import {
  clearAllOfflineData,
  listOfflineOperations,
  removeOfflineOperation,
  updateOfflineOperation,
} from "./offlineStore";

const AppContext = createContext(null);
const ACTIVE_BIZ_KEY = "dukapilot_active_business_id";
const LANG_KEY = "dukapilot_lang";

export function AppProvider({ children }) {
  const [user, setUser] = useState(null);
  const [businesses, setBusinesses] = useState([]);
  const [activeBusinessId, setActiveBusinessId] = useState("");
  const [loadingAuth, setLoadingAuth] = useState(true);
  const [lang, setLangState] = useState("en");
  const [isOnline, setIsOnline] = useState(true);
  const [simulateOffline, setSimulateOffline] = useState(false);
  const [pendingOps, setPendingOps] = useState([]);
  const [syncing, setSyncing] = useState(false);
  const [quickRecordOpen, setQuickRecordOpen] = useState(false);
  const [quickRecordInitialType, setQuickRecordInitialType] = useState("cash_sale");
  const [refreshTick, setRefreshTick] = useState(0);
  const [toast, setToast] = useState(null);

  const effectiveOnline = isOnline && !simulateOffline;

  const showToast = useCallback((message, tone = "success") => {
    setToast({ message, tone, id: Date.now() });
    setTimeout(() => {
      setToast((prev) => (prev && Date.now() - prev.id >= 3800 ? null : prev));
    }, 4000);
  }, []);

  const triggerRefresh = useCallback(() => {
    setRefreshTick((t) => t + 1);
  }, []);

  const setLang = useCallback((nextLang) => {
    setLangState(nextLang);
    if (typeof window !== "undefined") {
      window.localStorage.setItem(LANG_KEY, nextLang);
    }
  }, []);

  const t = useCallback((path) => getTranslation(lang, path), [lang]);

  const refreshPendingOps = useCallback(async (bizId) => {
    try {
      const ops = await listOfflineOperations(bizId || activeBusinessId);
      setPendingOps(ops);
    } catch {
      setPendingOps([]);
    }
  }, [activeBusinessId]);

  const loadSession = useCallback(async () => {
    try {
      const me = await apiRequest("/auth/me");
      setUser(me);
      if (me?.preferred_language && typeof window !== "undefined" && !window.localStorage.getItem(LANG_KEY)) {
        setLangState(me.preferred_language);
      }
      const list = await apiRequest("/businesses");
      setBusinesses(list);
      const savedId = typeof window !== "undefined" ? window.localStorage.getItem(ACTIVE_BIZ_KEY) : "";
      const match = list.find((b) => b.id === savedId) || list[0];
      if (match) {
        setActiveBusinessId(match.id);
        if (typeof window !== "undefined") window.localStorage.setItem(ACTIVE_BIZ_KEY, match.id);
      } else {
        setActiveBusinessId("");
      }
    } catch {
      setUser(null);
      setBusinesses([]);
      setActiveBusinessId("");
    } finally {
      setLoadingAuth(false);
    }
  }, []);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const savedLang = window.localStorage.getItem(LANG_KEY);
      if (savedLang === "en" || savedLang === "sw") setLangState(savedLang);
      setIsOnline(navigator.onLine);
      const handleOnline = () => setIsOnline(true);
      const handleOffline = () => setIsOnline(false);
      window.addEventListener("online", handleOnline);
      window.addEventListener("offline", handleOffline);
      if ("serviceWorker" in navigator) {
        navigator.serviceWorker.register("/sw.js").catch(() => {});
      }
      loadSession();
      return () => {
        window.removeEventListener("online", handleOnline);
        window.removeEventListener("offline", handleOffline);
      };
    }
  }, [loadSession]);

  useEffect(() => {
    if (activeBusinessId) {
      refreshPendingOps(activeBusinessId);
    }
  }, [activeBusinessId, refreshPendingOps]);

  const syncOfflineNow = useCallback(async () => {
    if (!activeBusinessId || !effectiveOnline) return;
    const ops = await listOfflineOperations(activeBusinessId);
    const toSync = ops.filter((o) => o.status === "pending_sync");
    if (toSync.length === 0) return;

    setSyncing(true);
    try {
      const res = await apiRequest(`/businesses/${activeBusinessId}/sync`, {
        method: "POST",
        body: {
          operations: toSync.map((o) => ({
            client_operation_id: o.client_operation_id,
            operation_type: o.operation_type || "transaction",
            payload: o.payload,
          })),
        },
      });
      for (const item of res.results || []) {
        const orig = toSync.find((x) => x.client_operation_id === item.client_operation_id);
        if (!orig) continue;
        if (item.status === "confirmed") {
          await removeOfflineOperation(orig.client_operation_id);
        } else {
          await updateOfflineOperation({
            ...orig,
            status: item.status,
            error_message: item.message || "Could not sync automatically",
          });
        }
      }
      await refreshPendingOps(activeBusinessId);
      triggerRefresh();
      if (res.confirmed_count > 0 || res.duplicate_count > 0) {
        showToast(
          lang === "sw"
            ? `Miamala ${res.confirmed_count} imesawazishwa kwa mafanikio.`
            : `Synced ${res.confirmed_count} offline transaction(s) cleanly.`
        );
      }
      if (res.conflict_count > 0 || res.rejected_count > 0) {
        showToast("Some offline entries need your attention under Activity.", "warning");
      }
    } catch (err) {
      showToast(err.message || "Sync could not finish — will retry when connected.", "error");
    } finally {
      setSyncing(false);
    }
  }, [activeBusinessId, effectiveOnline, lang, refreshPendingOps, showToast, triggerRefresh]);

  // Automatically sync pending operations when connection returns
  useEffect(() => {
    if (effectiveOnline && activeBusinessId) {
      const hasPending = pendingOps.some((o) => o.status === "pending_sync");
      if (hasPending && !syncing) {
        syncOfflineNow();
      }
    }
  }, [effectiveOnline, activeBusinessId, pendingOps, syncing, syncOfflineNow]);

  const selectBusiness = useCallback((id) => {
    setActiveBusinessId(id);
    if (typeof window !== "undefined") {
      window.localStorage.setItem(ACTIVE_BIZ_KEY, id);
    }
    triggerRefresh();
  }, [triggerRefresh]);

  const signOut = useCallback(async () => {
    try {
      await apiRequest("/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    setStoredToken("");
    await clearAllOfflineData();
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(ACTIVE_BIZ_KEY);
    }
    setUser(null);
    setBusinesses([]);
    setActiveBusinessId("");
    setPendingOps([]);
  }, []);

  const demoSignIn = useCallback(async (role = "owner") => {
    const res = await apiRequest(`/auth/demo-login?role=${role}`, { method: "POST" });
    if (res.access_token) setStoredToken(res.access_token);
    await loadSession();
    return res;
  }, [loadSession]);

  const openQuickRecord = useCallback((txType = "cash_sale") => {
    setQuickRecordInitialType(txType);
    setQuickRecordOpen(true);
  }, []);

  const activeBusiness = businesses.find((b) => b.id === activeBusinessId) || null;

  return (
    <AppContext.Provider
      value={{
        user,
        businesses,
        activeBusiness,
        activeBusinessId,
        loadingAuth,
        lang,
        setLang,
        t,
        isOnline,
        effectiveOnline,
        simulateOffline,
        setSimulateOffline,
        pendingOps,
        refreshPendingOps,
        syncing,
        syncOfflineNow,
        loadSession,
        selectBusiness,
        signOut,
        demoSignIn,
        quickRecordOpen,
        setQuickRecordOpen,
        quickRecordInitialType,
        openQuickRecord,
        refreshTick,
        triggerRefresh,
        toast,
        showToast,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}
