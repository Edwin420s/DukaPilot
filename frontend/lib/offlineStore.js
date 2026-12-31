/**
 * Offline-First IndexedDB Store for DukaPilot PWA.
 * Stores:
 * - pendingOps: offline drafts, pending sync items, conflicts & rejected ops
 * - cache: locally cached products, accounts, customers, suppliers per business
 * Cleared cleanly on device logout.
 */

const DB_NAME = "dukapilot_offline_db";
const DB_VERSION = 1;
const STORE_QUEUE = "pending_ops";
const STORE_CACHE = "local_cache";

function hasIndexedDB() {
  return typeof window !== "undefined" && typeof window.indexedDB !== "undefined";
}

function openDB() {
  return new Promise((resolve, reject) => {
    if (!hasIndexedDB()) {
      resolve(null);
      return;
    }
    const req = window.indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_QUEUE)) {
        const s = db.createObjectStore(STORE_QUEUE, { keyPath: "client_operation_id" });
        s.createIndex("business_id", "business_id", { unique: false });
      }
      if (!db.objectStoreNames.contains(STORE_CACHE)) {
        db.createObjectStore(STORE_CACHE, { keyPath: "cache_key" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export function createOperationId() {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return `op_${crypto.randomUUID()}`;
  }
  return `op_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}

export async function saveOfflineOperation(businessId, payload, status = "pending_sync") {
  const op = {
    client_operation_id: payload.client_operation_id || createOperationId(),
    business_id: businessId,
    operation_type: "transaction",
    payload,
    status, // draft | pending_sync | confirmed | conflict | rejected
    error_message: "",
    created_at: new Date().toISOString(),
  };
  const db = await openDB();
  if (!db) return op;
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_QUEUE, "readwrite");
    tx.objectStore(STORE_QUEUE).put(op);
    tx.oncomplete = () => resolve(op);
    tx.onerror = () => reject(tx.error);
  });
}

export async function listOfflineOperations(businessId) {
  const db = await openDB();
  if (!db) return [];
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_QUEUE, "readonly");
    const req = tx.objectStore(STORE_QUEUE).getAll();
    req.onsuccess = () => {
      const rows = (req.result || []).filter((r) => !businessId || r.business_id === businessId);
      rows.sort((a, b) => (b.created_at || "").localeCompare(a.created_at || ""));
      resolve(rows);
    };
    req.onerror = () => reject(req.error);
  });
}

export async function updateOfflineOperation(op) {
  const db = await openDB();
  if (!db) return;
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_QUEUE, "readwrite");
    tx.objectStore(STORE_QUEUE).put(op);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function removeOfflineOperation(clientOperationId) {
  const db = await openDB();
  if (!db) return;
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_QUEUE, "readwrite");
    tx.objectStore(STORE_QUEUE).delete(clientOperationId);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function cacheBusinessData(businessId, key, data) {
  const db = await openDB();
  if (!db) return;
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_CACHE, "readwrite");
    tx.objectStore(STORE_CACHE).put({
      cache_key: `${businessId}:${key}`,
      data,
      updated_at: new Date().toISOString(),
    });
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function readCachedBusinessData(businessId, key) {
  const db = await openDB();
  if (!db) return null;
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_CACHE, "readonly");
    const req = tx.objectStore(STORE_CACHE).get(`${businessId}:${key}`);
    req.onsuccess = () => resolve(req.result ? req.result.data : null);
    req.onerror = () => reject(req.error);
  });
}

export async function clearAllOfflineData() {
  const db = await openDB();
  if (!db) return;
  return new Promise((resolve) => {
    const tx = db.transaction([STORE_QUEUE, STORE_CACHE], "readwrite");
    tx.objectStore(STORE_QUEUE).clear();
    tx.objectStore(STORE_CACHE).clear();
    tx.oncomplete = () => resolve();
    tx.onerror = () => resolve();
  });
}
