/**
 * Browser IndexedDB offline draft queue (with automatic in-memory fallback for headless test envs).
 * Ensures mobile/desktop PWA edits made while offline are preserved with their ancestor ETag & content
 * and replayed cleanly via deterministic diff3 3-way merge on reconnect.
 */

export interface OfflineDraftEntry {
  key: string;
  vaultId: string;
  path: string;
  draftContent: string;
  baseEtag: string | null;
  baseContent: string | null;
  updatedAtMs: number;
}

const DB_NAME = "aim-md-offline-v1";
const STORE_NAME = "drafts";
const memoryFallback = new Map<string, OfflineDraftEntry>();

function hasIndexedDb(): boolean {
  return typeof indexedDB !== "undefined" && indexedDB !== null;
}

function openDraftDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: "key" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export function makeDraftKey(vaultId: string, path: string): string {
  return `${vaultId}::${path}`;
}

export async function enqueueOfflineDraft(
  entry: Omit<OfflineDraftEntry, "key" | "updatedAtMs">
): Promise<OfflineDraftEntry> {
  const record: OfflineDraftEntry = {
    ...entry,
    key: makeDraftKey(entry.vaultId, entry.path),
    updatedAtMs: Date.now(),
  };

  if (!hasIndexedDb()) {
    memoryFallback.set(record.key, record);
    return record;
  }

  try {
    const db = await openDraftDb();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, "readwrite");
      tx.objectStore(STORE_NAME).put(record);
      tx.oncomplete = () => {
        db.close();
        resolve();
      };
      tx.onerror = () => {
        db.close();
        reject(tx.error);
      };
    });
  } catch {
    memoryFallback.set(record.key, record);
  }
  return record;
}

export async function listOfflineDrafts(vaultId?: string | null): Promise<OfflineDraftEntry[]> {
  let all: OfflineDraftEntry[] = [];
  if (!hasIndexedDb()) {
    all = Array.from(memoryFallback.values());
  } else {
    try {
      const db = await openDraftDb();
      all = await new Promise<OfflineDraftEntry[]>((resolve, reject) => {
        const tx = db.transaction(STORE_NAME, "readonly");
        const req = tx.objectStore(STORE_NAME).getAll();
        req.onsuccess = () => {
          db.close();
          resolve((req.result as OfflineDraftEntry[]) || []);
        };
        req.onerror = () => {
          db.close();
          reject(req.error);
        };
      });
    } catch {
      all = Array.from(memoryFallback.values());
    }
  }
  const filtered = vaultId ? all.filter((d) => d.vaultId === vaultId) : all;
  return filtered.sort((a, b) => a.updatedAtMs - b.updatedAtMs);
}

export async function removeOfflineDraft(vaultId: string, path: string): Promise<void> {
  const key = makeDraftKey(vaultId, path);
  memoryFallback.delete(key);
  if (!hasIndexedDb()) return;
  try {
    const db = await openDraftDb();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, "readwrite");
      tx.objectStore(STORE_NAME).delete(key);
      tx.oncomplete = () => {
        db.close();
        resolve();
      };
      tx.onerror = () => {
        db.close();
        reject(tx.error);
      };
    });
  } catch {
    // ignore
  }
}

export async function clearAllOfflineDraftsForTest(): Promise<void> {
  memoryFallback.clear();
}
