export interface VaultInfo {
  id: string;
  name: string;
  path: string;
  daily_folder: string;
  templates_folder: string;
  read_only: boolean;
}

export interface TreeNode {
  name: string;
  path: string;
  type: "folder" | "file";
  children?: TreeNode[];
}

export interface HeadingItem {
  level: number;
  text: string;
  slug: string;
  line_number: number;
}

export interface TaskItem {
  path?: string;
  note_title?: string;
  line_number: number;
  checked: boolean;
  status: string;
  text: string;
  due_date: string | null;
}

export interface NotePayload {
  path: string;
  content: string;
  etag: string;
  mtime_ms: number;
  size_bytes: number;
  title: string;
  frontmatter: Record<string, unknown>;
  tags: string[];
  headings: HeadingItem[];
  tasks: TaskItem[];
}

export interface BacklinkItem {
  source_path: string;
  source_title: string;
  target_raw: string;
  heading: string | null;
  alias: string | null;
  is_embed: boolean;
  line_number: number;
  context: string;
}

export interface OutgoingLinkItem {
  target_raw: string;
  resolved_path: string | null;
  heading: string | null;
  alias: string | null;
  is_embed: boolean;
  line_number: number;
  context: string;
}

export interface BacklinksResponse {
  path: string;
  backlinks: BacklinkItem[];
  outgoing: OutgoingLinkItem[];
  unlinked_mentions: Array<{
    source_path: string;
    source_title: string;
    line_number: number;
    context: string;
  }>;
}

export interface GraphResponse {
  nodes: Array<{ id: string; label: string; path: string; exists: boolean }>;
  edges: Array<{ source: string; target: string }>;
}

export interface CalendarDaySummary {
  date: string;
  path: string;
  total_tasks: number;
  completed_tasks: number;
  headings_count: number;
}

export interface CalendarMonthResponse {
  year: number;
  month: number;
  days_in_month: number;
  first_weekday_sun0: number;
  daily_folder: string;
  days: Record<string, CalendarDaySummary>;
}

export interface SearchHit {
  path: string;
  title: string;
  snippet: string;
  score: number;
  fts_score?: number;
  semantic_score?: number;
}

export interface SearchResponse {
  mode: "hybrid" | "fts5";
  results: SearchHit[];
}

export class ConflictHttpError extends Error {
  currentEtag: string | null;
  currentContent: string | null;
  constructor(message: string, currentEtag: string | null, currentContent: string | null) {
    super(message);
    this.name = "ConflictHttpError";
    this.currentEtag = currentEtag;
    this.currentContent = currentContent;
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (res.status === 409) {
    const body = await res.json().catch(() => ({}));
    const detail = body?.detail ?? {};
    throw new ConflictHttpError(
      detail.message || "Concurrent edit conflict (409)",
      detail.current_etag ?? null,
      detail.current_content ?? null
    );
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(typeof body?.detail === "string" ? body.detail : `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const aimApi = {
  listVaults: () =>
    requestJson<{ active_vault_id: string | null; vaults: VaultInfo[] }>("/api/vaults"),

  registerVault: (payload: {
    name: string;
    path: string;
    daily_folder?: string;
    read_only?: boolean;
    activate?: boolean;
  }) =>
    requestJson<{ vault: VaultInfo; active_vault_id: string }>("/api/vaults", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  activateVault: (vaultId: string) =>
    requestJson<{ active_vault_id: string; vault: VaultInfo }>(`/api/vaults/${vaultId}/activate`, {
      method: "POST",
    }),

  getTree: (vaultId: string) =>
    requestJson<{ tree: TreeNode[]; files: string[] }>(`/api/vaults/${vaultId}/tree`),

  readNote: (vaultId: string, path: string) =>
    requestJson<NotePayload>(`/api/vaults/${vaultId}/notes?path=${encodeURIComponent(path)}`),

  writeNote: (
    vaultId: string,
    payload: { path: string; content: string; expected_etag?: string | null; create_only?: boolean }
  ) =>
    requestJson<NotePayload>(`/api/vaults/${vaultId}/notes`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  saveConflictCopy: (vaultId: string, payload: { path: string; content: string; device_tag?: string }) =>
    requestJson<{ path: string; etag: string }>(`/api/vaults/${vaultId}/notes/conflict-copy`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteNote: (vaultId: string, path: string, expectedEtag?: string) => {
    const qs = new URLSearchParams({ path });
    if (expectedEtag) qs.set("expected_etag", expectedEtag);
    return requestJson<{ deleted: string }>(`/api/vaults/${vaultId}/notes?${qs.toString()}`, {
      method: "DELETE",
    });
  },

  toggleTask: (vaultId: string, payload: { path: string; line_number: number; expected_etag?: string }) =>
    requestJson<{ path: string; content: string; etag: string; tasks: TaskItem[] }>(
      `/api/vaults/${vaultId}/notes/toggle-task`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  getBacklinks: (vaultId: string, path: string) =>
    requestJson<BacklinksResponse>(`/api/vaults/${vaultId}/backlinks?path=${encodeURIComponent(path)}`),

  getGraph: (vaultId: string, center?: string, depth = 2) => {
    const qs = new URLSearchParams({ depth: String(depth) });
    if (center) qs.set("center", center);
    return requestJson<GraphResponse>(`/api/vaults/${vaultId}/graph?${qs.toString()}`);
  },

  getTags: (vaultId: string) =>
    requestJson<{ tags: Array<{ tag: string; count: number }> }>(`/api/vaults/${vaultId}/tags`),

  getTasks: (vaultId: string) =>
    requestJson<{ tasks: TaskItem[] }>(`/api/vaults/${vaultId}/tasks`),

  getCalendarMonth: (vaultId: string, year: number, month: number) =>
    requestJson<CalendarMonthResponse>(`/api/vaults/${vaultId}/calendar?year=${year}&month=${month}`),

  openOrCreateDaily: (vaultId: string, dateIso: string) =>
    requestJson<{ created: boolean; date: string; note: { path: string; content: string; etag: string } }>(
      `/api/vaults/${vaultId}/calendar/daily/${encodeURIComponent(dateIso)}`,
      { method: "POST" }
    ),

  search: (vaultId: string, q: string, semantic = true) =>
    requestJson<SearchResponse>(
      `/api/vaults/${vaultId}/search?q=${encodeURIComponent(q)}&semantic=${semantic ? "true" : "false"}`
    ),
};
