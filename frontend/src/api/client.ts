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

export interface CalendarWeekSummary {
  period: string;
  week_num: number;
  start_date: string;
  end_date: string;
  path: string;
  exists: boolean;
}

export interface CalendarMonthlyNoteSummary {
  period: string;
  path: string;
  exists: boolean;
}

export interface CalendarMonthResponse {
  year: number;
  month: number;
  days_in_month: number;
  first_weekday_sun0: number;
  daily_folder: string;
  days: Record<string, CalendarDaySummary>;
  weeks?: CalendarWeekSummary[];
  monthly_note?: CalendarMonthlyNoteSummary;
}

export interface PeriodicRollupSummary {
  period: string;
  kind: "weekly" | "monthly";
  start_date: string;
  end_date: string;
  total_span_days: number;
  days_logged: number;
  total_tasks: number;
  completed_tasks: number;
  open_tasks_count: number;
  completion_pct: number;
}

export type CanvasNodeType = "text" | "file" | "link" | "group";
export type CanvasSide = "top" | "right" | "bottom" | "left";

export interface CanvasNodeItem {
  id: string;
  type: CanvasNodeType;
  x: number;
  y: number;
  width: number;
  height: number;
  color?: string;
  text?: string;
  file?: string;
  subpath?: string;
  url?: string;
  label?: string;
}

export interface CanvasEdgeItem {
  id: string;
  fromNode: string;
  fromSide?: CanvasSide;
  toNode: string;
  toSide?: CanvasSide;
  fromEnd?: "none" | "arrow";
  toEnd?: "none" | "arrow";
  color?: string;
  label?: string;
}

export interface CanvasSummaryItem {
  path: string;
  name: string;
  node_count: number;
  edge_count: number;
  mtime_ms: number;
  size_bytes: number;
}

export interface CanvasFilePreview {
  exists: boolean;
  kind?: "note" | "asset";
  title: string;
  excerpt: string;
}

export interface FsQuickRoot {
  label: string;
  kind: string;
  path: string;
}

export interface FsBreadcrumb {
  label: string;
  path: string;
}

export interface FsVaultHint {
  has_obsidian: boolean;
  has_aim_md: boolean;
  has_daily_notes: boolean;
  md_count: number;
  is_vault_candidate: boolean;
}

export interface FsDirectoryEntry extends FsVaultHint {
  name: string;
  path: string;
}

export interface FsBrowseResponse {
  current_path: string;
  current_name: string;
  parent_path: string | null;
  breadcrumbs: FsBreadcrumb[];
  quick_roots: FsQuickRoot[];
  current_hint: FsVaultHint;
  directories: FsDirectoryEntry[];
  permission_denied: boolean;
  truncated: boolean;
}

export interface CanvasBoardPayload {
  path: string;
  name: string;
  etag: string;
  mtime_ms: number;
  size_bytes: number;
  nodes: CanvasNodeItem[];
  edges: CanvasEdgeItem[];
  file_previews: Record<string, CanvasFilePreview>;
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

export interface QueryExecutionResponse {
  view: "table" | "list" | "cards" | "tasks";
  columns?: string[];
  rows?: Array<Record<string, unknown> & { path: string; title: string }>;
  tasks?: TaskItem[];
  count: number;
}

export interface KanbanCardItem {
  line_number: number;
  checked: boolean;
  status: string;
  text: string;
  tags: string[];
  due_date: string | null;
}

export interface KanbanColumnItem {
  index: number;
  title: string;
  heading_line: number;
  cards: KanbanCardItem[];
}

export interface KanbanBoardResponse {
  path: string;
  title: string;
  etag: string;
  is_kanban: boolean;
  frontmatter: Record<string, unknown>;
  columns: KanbanColumnItem[];
}

export interface MediaBookmarkItem {
  offset_ms: number;
  timestamp: string;
  label: string;
  created_at_iso: string | null;
  photo_path: string | null;
  photo_url: string | null;
}

export interface AudioSidecarInfo {
  schema_version: string;
  recorder: string;
  source_type: string;
  direction: string;
  phone_number: string | null;
  contact_name: string | null;
  voip_app: string | null;
  started_at_iso: string | null;
  duration_ms: number;
  codec: string;
  sample_rate_hz: number;
  bitrate_bps: number;
  sha256: string | null;
  integrity_verified: boolean | null;
  location: {
    lat: number;
    lon: number;
    accuracy_m: number | null;
    label: string | null;
  } | null;
  provenance: {
    chain_seq: number;
    prev_sha256: string;
    chain_hash: string;
  } | null;
  bookmarks: MediaBookmarkItem[];
  notes: string;
}

export interface MediaInspectResponse {
  kind: "audio" | "image";
  path: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  stream_url: string;
  sidecar: AudioSidecarInfo | null;
}

export type SyncTransportKind = "peer" | "webdav" | "s3" | "git";

export interface SyncTargetConfig {
  transport: SyncTransportKind;
  endpoint: string;
  peer_vault_id: string;
  bucket: string;
  prefix: string;
  region: string;
  git_remote: string;
  git_branch: string;
  encrypt_aimenc1: boolean;
  auto_sync_enabled?: boolean;
  auto_sync_interval_sec?: number;
  device_id: string;
}

export interface StoredSecretsSummary {
  keyring_available: boolean;
  has_passphrase: boolean;
  has_peer_token: boolean;
  has_webdav_creds: boolean;
  has_s3_creds: boolean;
}

export interface HostPairingStatus {
  active: boolean;
  token_hint: string | null;
  endpoint: string | null;
  encrypt_aimenc1: boolean;
  created_at: string | null;
}

export interface SyncStatusResponse {
  device_id: string;
  last_sync_iso: string | null;
  last_result: Record<string, unknown> | null;
  tracked_files: number;
  target_config: SyncTargetConfig;
  stored_secrets?: StoredSecretsSummary;
  host_pairing?: HostPairingStatus;
}

export interface NetworkEndpointCandidate {
  ip: string;
  label: string;
  url: string;
  kind: "tailscale" | "lan" | "loopback";
}

export interface PairingInviteResponse {
  pairing_code: string;
  endpoint: string;
  vault_id: string;
  vault_name: string;
  encrypt_aimenc1: boolean;
  token_hint: string;
  created_at: string;
}

export interface SyncRunResponse {
  transport?: string;
  pushed?: number;
  pulled?: number;
  merged?: number;
  conflicts?: number;
  unchanged?: number;
  encrypted?: boolean;
  committed?: boolean;
  synced_at?: string;
}

export interface AiAssistantConfig {
  provider: "ollama" | "openai-compat" | "aim-vault-proxy";
  base_url: string;
  model: string;
  keyring_key: string;
}

export interface WikilinkSuggestion {
  target_path: string;
  target_stem: string;
  target_title: string;
  matched_term: string;
  occurrences: number;
}

export interface PublishSiteResponse {
  output_dir: string;
  site_title: string;
  exported_notes: number;
  index_html: string;
  generated_at: string;
}

export interface TauriDaemonStatus {
  healthy: boolean;
  port: number;
  base_url: string;
  mode: string;
  error: string | null;
  stderr: string[];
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

export class ApiHttpError extends Error {
  status: number;
  detail: string;
  constructor(status: number, detail: string) {
    super(detail || `HTTP ${status}`);
    this.name = "ApiHttpError";
    this.status = status;
    this.detail = detail || `HTTP ${status}`;
  }
}

export function getAimMdApiToken(): string {
  if (typeof window === "undefined") return "";
  const winTok = (window as unknown as { __AIM_MD_TOKEN__?: string }).__AIM_MD_TOKEN__;
  if (winTok && winTok.trim()) return winTok.trim();

  if (typeof document !== "undefined") {
    const meta = document.querySelector('meta[name="aim-md-token"]');
    const metaTok = meta?.getAttribute("content");
    if (metaTok && metaTok.trim()) return metaTok.trim();
  }

  try {
    const params = new URLSearchParams(window.location.search);
    const qTok = params.get("token");
    if (qTok && qTok.trim()) {
      window.sessionStorage?.setItem("aim-md-api-token", qTok.trim());
      return qTok.trim();
    }
    return (
      window.sessionStorage?.getItem("aim-md-api-token") ||
      window.localStorage?.getItem("aim-md-api-token") ||
      ""
    ).trim();
  } catch {
    return "";
  }
}

export function getAimMdBaseUrl(): string {
  if (typeof window === "undefined") return "";
  const raw = (window as unknown as { __AIM_MD_DAEMON_URL__?: string }).__AIM_MD_DAEMON_URL__;
  if (raw && raw.trim()) {
    return raw.trim().replace(/\/+$/, "");
  }
  return "";
}

export function getTauriDaemonStatus(): TauriDaemonStatus | null {
  if (typeof window === "undefined") return null;
  const st = (window as unknown as { __AIM_MD_DAEMON_STATUS__?: TauriDaemonStatus | null })
    .__AIM_MD_DAEMON_STATUS__;
  return st ?? null;
}

export function resolveAimMdApiUrl(url: string): string {
  if (!url.startsWith("/") || url.startsWith("//")) return url;
  const base = getAimMdBaseUrl();
  return base ? `${base}${url}` : url;
}

export function resolveAimMdMediaUrl(url: string | null): string | null {
  if (!url) return null;
  const resolved = resolveAimMdApiUrl(url);
  const base = getAimMdBaseUrl();
  const tok = getAimMdApiToken();
  if (base && tok && !/[?&]token=/.test(resolved)) {
    const sep = resolved.includes("?") ? "&" : "?";
    return `${resolved}${sep}token=${encodeURIComponent(tok)}`;
  }
  return resolved;
}

export function buildVaultWsUrl(vaultId: string): string {
  const daemonBase = getAimMdBaseUrl();
  const tok = getAimMdApiToken();
  let wsOrigin: string;
  if (daemonBase) {
    wsOrigin = daemonBase.replace(/^http:/i, "ws:").replace(/^https:/i, "wss:");
  } else {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    wsOrigin = `${proto}//${window.location.host}`;
  }
  const base = `${wsOrigin}/ws/vaults/${encodeURIComponent(vaultId)}`;
  return tok ? `${base}?token=${encodeURIComponent(tok)}` : base;
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const tok = getAimMdApiToken();
  const authHeaders: Record<string, string> = tok ? { Authorization: `Bearer ${tok}` } : {};
  const res = await fetch(resolveAimMdApiUrl(url), {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders,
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
    const detail = typeof body?.detail === "string" ? body.detail : `HTTP ${res.status}`;
    throw new ApiHttpError(res.status, detail);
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
    requestJson<{ active_vault_id: string; vault: VaultInfo }>(`/api/vaults/${encodeURIComponent(vaultId)}/activate`, {
      method: "POST",
    }),

  removeVault: (vaultId: string) =>
    requestJson<{ removed: string; active_vault_id: string | null }>(
      `/api/vaults/${encodeURIComponent(vaultId)}`,
      { method: "DELETE" }
    ),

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

  executeQuery: (vaultId: string, query: string, syntax: "aim-query" | "dataview" = "aim-query") =>
    requestJson<QueryExecutionResponse>(`/api/vaults/${vaultId}/query`, {
      method: "POST",
      body: JSON.stringify({ query, syntax }),
    }),

  getKanbanBoard: (vaultId: string, path: string) =>
    requestJson<KanbanBoardResponse>(`/api/vaults/${vaultId}/kanban?path=${encodeURIComponent(path)}`),

  moveKanbanCard: (
    vaultId: string,
    payload: {
      path: string;
      card_line_number: number;
      target_column_index: number;
      target_position?: number;
      expected_etag?: string;
    }
  ) =>
    requestJson<KanbanBoardResponse>(`/api/vaults/${vaultId}/kanban/move`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  addKanbanCard: (
    vaultId: string,
    payload: { path: string; column_index: number; text: string; checked?: boolean; expected_etag?: string }
  ) =>
    requestJson<KanbanBoardResponse>(`/api/vaults/${vaultId}/kanban/add-card`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  addKanbanColumn: (
    vaultId: string,
    payload: { path: string; title: string; expected_etag?: string }
  ) =>
    requestJson<KanbanBoardResponse>(`/api/vaults/${vaultId}/kanban/add-column`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  inspectMedia: (vaultId: string, path: string, sourceNote?: string) => {
    const qs = new URLSearchParams({ path });
    if (sourceNote) qs.set("source_note", sourceNote);
    return requestJson<MediaInspectResponse>(`/api/vaults/${vaultId}/media/inspect?${qs.toString()}`);
  },

  getTasksFiltered: (
    vaultId: string,
    params?: { checked?: boolean | null; tag?: string | null; folder?: string | null }
  ) => {
    const qs = new URLSearchParams();
    if (params?.checked !== undefined && params.checked !== null) {
      qs.set("checked", String(params.checked));
    }
    if (params?.tag) qs.set("tag", params.tag);
    if (params?.folder) qs.set("folder", params.folder);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return requestJson<{ tasks: TaskItem[] }>(`/api/vaults/${vaultId}/tasks${suffix}`);
  },

  getSyncStatus: (vaultId: string) =>
    requestJson<SyncStatusResponse>(`/api/vaults/${vaultId}/sync/status`),

  getSyncNetworkEndpoints: (vaultId: string) =>
    requestJson<{
      is_loopback_bind: boolean;
      bind_host: string;
      port: number;
      endpoints: NetworkEndpointCandidate[];
    }>(`/api/vaults/${vaultId}/sync/network-endpoints`),

  createSyncPairingInvite: (
    vaultId: string,
    payload: {
      endpoint: string;
      encrypt_aimenc1?: boolean;
      passphrase?: string;
      remember_secrets?: boolean;
    }
  ) =>
    requestJson<{
      invite: PairingInviteResponse;
      stored_secrets: StoredSecretsSummary;
      is_loopback_bind: boolean;
    }>(`/api/vaults/${vaultId}/sync/pairing/create`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  revokeSyncPairingInvite: (vaultId: string) =>
    requestJson<{ revoked: boolean; host_pairing: HostPairingStatus }>(
      `/api/vaults/${vaultId}/sync/pairing`,
      { method: "DELETE" }
    ),

  applySyncPairingCode: (
    vaultId: string,
    payload: {
      pairing_code: string;
      passphrase?: string;
      remember_secrets?: boolean;
      auto_sync_enabled?: boolean;
      auto_sync_interval_sec?: number;
    }
  ) =>
    requestJson<{
      config: SyncTargetConfig;
      paired_vault_name: string;
      stored_secrets: StoredSecretsSummary;
      ephemeral_auth_token?: string | null;
    }>(`/api/vaults/${vaultId}/sync/pairing/apply`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  saveSyncCredentials: (
    vaultId: string,
    payload: {
      passphrase?: string;
      auth_token?: string;
      username?: string;
      password?: string;
      access_key_id?: string;
      secret_access_key?: string;
    }
  ) =>
    requestJson<{ stored_secrets: StoredSecretsSummary }>(
      `/api/vaults/${vaultId}/sync/credentials`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  clearSyncCredentials: (vaultId: string) =>
    requestJson<{ cleared: boolean; stored_secrets: StoredSecretsSummary }>(
      `/api/vaults/${vaultId}/sync/credentials`,
      { method: "DELETE" }
    ),

  saveSyncConfig: (vaultId: string, config: SyncTargetConfig) =>
    requestJson<{ config: SyncTargetConfig }>(`/api/vaults/${vaultId}/sync/config`, {
      method: "PUT",
      body: JSON.stringify(config),
    }),

  runSync: (
    vaultId: string,
    payload: Partial<SyncTargetConfig> & {
      remember_secrets?: boolean;
      passphrase?: string;
      auth_token?: string;
      username?: string;
      password?: string;
      access_key_id?: string;
      secret_access_key?: string;
    }
  ) =>
    requestJson<SyncRunResponse>(`/api/vaults/${vaultId}/sync/run`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  mergeOfflineDraft: (
    vaultId: string,
    payload: {
      path: string;
      draft_content: string;
      base_etag?: string | null;
      base_content?: string | null;
      device_id?: string;
    }
  ) =>
    requestJson<{
      status: "created" | "fast_forward" | "unchanged" | "merged_clean" | "conflict_copy_saved";
      note: { path: string; content: string; etag: string };
      conflict_path: string | null;
    }>(`/api/vaults/${vaultId}/sync/merge-draft`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getAiConfig: (vaultId: string) =>
    requestJson<{ config: AiAssistantConfig; auth_mode: string }>(`/api/vaults/${vaultId}/ai/config`),

  saveAiConfig: (vaultId: string, cfg: AiAssistantConfig) =>
    requestJson<{ config: AiAssistantConfig; auth_mode: string }>(`/api/vaults/${vaultId}/ai/config`, {
      method: "PUT",
      body: JSON.stringify(cfg),
    }),

  aiSummarize: (vaultId: string, path: string, ephemeralToken?: string) =>
    requestJson<{ path: string; mode: string; summary: string }>(
      `/api/vaults/${vaultId}/ai/summarize`,
      {
        method: "POST",
        body: JSON.stringify({ path, ephemeral_token: ephemeralToken || undefined }),
      }
    ),

  aiExtractTasks: (vaultId: string, path: string, ephemeralToken?: string) =>
    requestJson<{ path: string; mode: string; tasks: string[] }>(
      `/api/vaults/${vaultId}/ai/extract-tasks`,
      {
        method: "POST",
        body: JSON.stringify({ path, ephemeral_token: ephemeralToken || undefined }),
      }
    ),

  aiSuggestLinks: (vaultId: string, path: string) =>
    requestJson<{ path: string; suggestions: WikilinkSuggestion[] }>(
      `/api/vaults/${vaultId}/ai/suggest-links?path=${encodeURIComponent(path)}`
    ),

  aiApplyLinks: (
    vaultId: string,
    payload: { path: string; target_paths: string[]; expected_etag?: string }
  ) =>
    requestJson<{ path: string; content: string; etag: string; linked_count: number }>(
      `/api/vaults/${vaultId}/ai/apply-links`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  aiAskVault: (vaultId: string, question: string, ephemeralToken?: string) =>
    requestJson<{
      mode: string;
      answer: string;
      citations: Array<{ path: string; title: string; snippet: string }>;
    }>(`/api/vaults/${vaultId}/ai/ask`, {
      method: "POST",
      body: JSON.stringify({ question, ephemeral_token: ephemeralToken || undefined }),
    }),

  publishSite: (
    vaultId: string,
    payload: {
      output_dir: string;
      site_title: string;
      filter_tag?: string | null;
      filter_folder?: string | null;
      default_theme?: string;
      publish_all?: boolean;
    }
  ) =>
    requestJson<PublishSiteResponse>(`/api/vaults/${vaultId}/publish`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  openOrCreateWeekly: (vaultId: string, spec: string, refreshRollup = false) =>
    requestJson<{
      created: boolean;
      period: string;
      rollup: PeriodicRollupSummary;
      note: { path: string; content: string; etag: string };
    }>(
      `/api/vaults/${vaultId}/calendar/weekly/${encodeURIComponent(spec)}${
        refreshRollup ? "?refresh_rollup=true" : ""
      }`,
      { method: "POST" }
    ),

  openOrCreateMonthly: (vaultId: string, spec: string, refreshRollup = false) =>
    requestJson<{
      created: boolean;
      period: string;
      rollup: PeriodicRollupSummary;
      note: { path: string; content: string; etag: string };
    }>(
      `/api/vaults/${vaultId}/calendar/monthly/${encodeURIComponent(spec)}${
        refreshRollup ? "?refresh_rollup=true" : ""
      }`,
      { method: "POST" }
    ),

  listCanvases: (vaultId: string) =>
    requestJson<{ canvases: CanvasSummaryItem[] }>(`/api/vaults/${vaultId}/canvases`),

  readCanvas: (vaultId: string, path: string) =>
    requestJson<CanvasBoardPayload>(
      `/api/vaults/${vaultId}/canvas?path=${encodeURIComponent(path)}`
    ),

  writeCanvas: (
    vaultId: string,
    payload: {
      path: string;
      nodes: CanvasNodeItem[];
      edges: CanvasEdgeItem[];
      expected_etag?: string | null;
      create_only?: boolean;
    }
  ) =>
    requestJson<CanvasBoardPayload>(`/api/vaults/${vaultId}/canvas`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteCanvas: (vaultId: string, path: string, expectedEtag?: string | null) => {
    const qs = new URLSearchParams({ path });
    if (expectedEtag) qs.set("expected_etag", expectedEtag);
    return requestJson<{ deleted: string }>(`/api/vaults/${vaultId}/canvas?${qs.toString()}`, {
      method: "DELETE",
    });
  },

  browseFilesystem: (path?: string, showHidden = false) => {
    const qs = new URLSearchParams();
    if (path && path.trim()) qs.set("path", path.trim());
    if (showHidden) qs.set("show_hidden", "true");
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return requestJson<FsBrowseResponse>(`/api/fs/browse${suffix}`);
  },

  createHostFolder: (parentPath: string, name: string) =>
    requestJson<{ name: string; path: string }>("/api/fs/mkdir", {
      method: "POST",
      body: JSON.stringify({ parent_path: parentPath, name }),
    }),
};
