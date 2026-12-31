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

