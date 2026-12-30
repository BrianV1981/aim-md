import React, { useEffect, useState } from "react";
import {
  Check,
  Cloud,
  Copy,
  KeyRound,
  Link2,
  Lock,
  QrCode,
  RefreshCw,
  ShieldCheck,
  Trash2,
  UploadCloud,
  Wrench,
  Zap,
} from "lucide-react";
import {
  aimApi,
  NetworkEndpointCandidate,
  PairingInviteResponse,
  StoredSecretsSummary,
  SyncRunResponse,
  SyncStatusResponse,
  SyncTargetConfig,
  SyncTransportKind,
} from "../api/client";
import { OfflineDraftEntry } from "../sync/offlineQueue";
import { MatrixButton, MatrixChip } from "./MatrixControls";
import { QrCodeSvg } from "./QrCodeSvg";

const DEFAULT_CFG: SyncTargetConfig = {
  transport: "peer",
  endpoint: "",
  peer_vault_id: "",
  bucket: "",
  prefix: "aim-md",
  region: "auto",
  git_remote: "origin",
  git_branch: "main",
  encrypt_aimenc1: false,
  auto_sync_enabled: false,
  auto_sync_interval_sec: 120,
  device_id: "local-pwa",
};

const EMPTY_SECRETS_SUMMARY: StoredSecretsSummary = {
  keyring_available: false,
  has_passphrase: false,
  has_peer_token: false,
  has_webdav_creds: false,
  has_s3_creds: false,
};

export const SyncModal: React.FC<{
  open: boolean;
  vaultId: string | null;
  offlineDrafts: OfflineDraftEntry[];
  onClose: () => void;
  onFlushOfflineQueue: () => Promise<void>;
  onSyncCompleted: (latestConfig?: SyncTargetConfig) => void;
}> = ({ open, vaultId, offlineDrafts, onClose, onFlushOfflineQueue, onSyncCompleted }) => {
  const [uiTab, setUiTab] = useState<"easy" | "advanced">("easy");
  const [status, setStatus] = useState<SyncStatusResponse | null>(null);
  const [cfg, setCfg] = useState<SyncTargetConfig>(DEFAULT_CFG);
  const [storedSecrets, setStoredSecrets] = useState<StoredSecretsSummary>(EMPTY_SECRETS_SUMMARY);
  const [rememberSecrets, setRememberSecrets] = useState(true);

  // Easy-Pair state
  const [pasteCode, setPasteCode] = useState("");
  const [netCandidates, setNetCandidates] = useState<NetworkEndpointCandidate[]>([]);
  const [isLoopbackBind, setIsLoopbackBind] = useState(false);
  const [hostEndpoint, setHostEndpoint] = useState("");
  const [hostEncrypt, setHostEncrypt] = useState(true);
  const [generatedInvite, setGeneratedInvite] = useState<PairingInviteResponse | null>(null);
  const [copiedCode, setCopiedCode] = useState(false);

  // Secret fields (always cleared from React RAM on close!)
  const [passphrase, setPassphrase] = useState("");
  const [authToken, setAuthToken] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [accessKeyId, setAccessKeyId] = useState("");
  const [secretAccessKey, setSecretAccessKey] = useState("");

  const [busy, setBusy] = useState(false);
  const [receipt, setReceipt] = useState<SyncRunResponse | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const clearEphemeralSecrets = () => {
    setPassphrase("");
    setAuthToken("");
    setPassword("");
    setAccessKeyId("");
    setSecretAccessKey("");
    setPasteCode("");
    setGeneratedInvite(null);
    setCopiedCode(false);
  };

  const handleClose = () => {
    clearEphemeralSecrets();
    onClose();
  };

  const refreshStatus = async (vid: string) => {
    const res = await aimApi.getSyncStatus(vid);
    setStatus(res);
    const mergedCfg = { ...DEFAULT_CFG, ...res.target_config };
    setCfg(mergedCfg);
    if (res.stored_secrets) {
      setStoredSecrets(res.stored_secrets);
      setRememberSecrets(res.stored_secrets.keyring_available);
    }
    // If user previously configured S3 / WebDAV / Git, default to Power-User tab so their target is front and center
    if (mergedCfg.transport !== "peer") {
      setUiTab("advanced");
    }
    return mergedCfg;
  };

  useEffect(() => {
    if (!open) {
      clearEphemeralSecrets();
      return;
    }
    if (!vaultId) return;
    setError(null);
    setNotice(null);
    setReceipt(null);

    refreshStatus(vaultId).catch(() => {});
    aimApi
      .getSyncNetworkEndpoints(vaultId)
      .then((net) => {
        setNetCandidates(net.endpoints || []);
        setIsLoopbackBind(Boolean(net.is_loopback_bind));
        if (net.endpoints && net.endpoints.length > 0) {
          setHostEndpoint(net.endpoints[0].url);
        }
      })
      .catch(() => {});

    return () => {
      clearEphemeralSecrets();
    };
  }, [open, vaultId]);

  if (!open || !vaultId) return null;

  const hasAnyStoredSecret =
    storedSecrets.has_passphrase ||
    storedSecrets.has_peer_token ||
    storedSecrets.has_webdav_creds ||
    storedSecrets.has_s3_creds;

  const setTransport = (t: SyncTransportKind) =>
    setCfg((prev) => ({
      ...prev,
      transport: t,
      encrypt_aimenc1: t === "git" ? false : prev.encrypt_aimenc1,
    }));

  const handleGenerateInvite = async () => {
    if (!hostEndpoint.trim()) {
      setError("Select or enter a reachable Tailscale / LAN URL first.");
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await aimApi.createSyncPairingInvite(vaultId, {
        endpoint: hostEndpoint.trim(),
        encrypt_aimenc1: hostEncrypt,
        passphrase: passphrase || undefined,
        remember_secrets: rememberSecrets,
      });
      setGeneratedInvite(res.invite);
      setStoredSecrets(res.stored_secrets);
      setIsLoopbackBind(res.is_loopback_bind);
      const updated = await aimApi.getSyncStatus(vaultId);
      setStatus(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create pairing invite");
    } finally {
      setBusy(false);
    }
  };

  const handleRevokeInvite = async () => {
    setBusy(true);
    setError(null);
    try {
      await aimApi.revokeSyncPairingInvite(vaultId);
      setGeneratedInvite(null);
      const updated = await aimApi.getSyncStatus(vaultId);
      setStatus(updated);
      setNotice("Revoked active host pairing invite.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke pairing invite");
    } finally {
      setBusy(false);
    }
  };

  const handlePairAndSync = async () => {
    if (!pasteCode.trim()) {
      setError("Paste an aimpair1:... pairing code from your other device.");
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    setReceipt(null);
    try {
      if (offlineDrafts.length > 0) {
        await onFlushOfflineQueue();
      }
      const applied = await aimApi.applySyncPairingCode(vaultId, {
        pairing_code: pasteCode.trim(),
        passphrase: passphrase || undefined,
        remember_secrets: rememberSecrets,
        auto_sync_enabled: Boolean(cfg.auto_sync_enabled ?? true),
        auto_sync_interval_sec: cfg.auto_sync_interval_sec ?? 120,
      });
      setCfg(applied.config);
      setStoredSecrets(applied.stored_secrets);

      if (applied.config.encrypt_aimenc1 && !passphrase && !applied.stored_secrets.has_passphrase) {
        setNotice(
          `Paired with "${applied.paired_vault_name}". Enter your AIMENC1 passphrase and click SYNC NOW.`
        );
        return;
      }

      const syncRes = await aimApi.runSync(vaultId, {
        ...applied.config,
        remember_secrets: rememberSecrets,
        passphrase: passphrase || undefined,
        auth_token: applied.ephemeral_auth_token || undefined,
      });
      setReceipt(syncRes);
      setPasteCode("");
      const latestCfg = await refreshStatus(vaultId);
      onSyncCompleted(latestCfg);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Pairing or initial sync failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveConfig = async () => {
    setError(null);
    setNotice(null);
    try {
      const saved = await aimApi.saveSyncConfig(vaultId, cfg);
      setCfg(saved.config);
      if (
        rememberSecrets &&
        (passphrase || authToken || username || password || accessKeyId || secretAccessKey)
      ) {
        const credRes = await aimApi.saveSyncCredentials(vaultId, {
          passphrase: passphrase || undefined,
          auth_token: authToken || undefined,
          username: username || undefined,
          password: password || undefined,
          access_key_id: accessKeyId || undefined,
          secret_access_key: secretAccessKey || undefined,
        });
        setStoredSecrets(credRes.stored_secrets);
      }
      setNotice("Saved sync target & background Auto-Sync preferences.");
      onSyncCompleted(saved.config);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save sync configuration");
    }
  };

  const handleForgetCredentials = async () => {
    setError(null);
    setNotice(null);
    try {
      const res = await aimApi.clearSyncCredentials(vaultId);
      setStoredSecrets(res.stored_secrets);
      clearEphemeralSecrets();
      setNotice("Cleared all saved sync keys from OS Keyring.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to clear OS Keyring credentials");
    }
  };

  const handleRunSync = async () => {
    setBusy(true);
    setError(null);
    setNotice(null);
    setReceipt(null);
    try {
      if (offlineDrafts.length > 0) {
        await onFlushOfflineQueue();
      }
      const saved = await aimApi.saveSyncConfig(vaultId, cfg);
      setCfg(saved.config);
      const res = await aimApi.runSync(vaultId, {
        ...saved.config,
        remember_secrets: rememberSecrets,
        passphrase: passphrase || undefined,
        auth_token: authToken || undefined,
        username: username || undefined,
        password: password || undefined,
        access_key_id: accessKeyId || undefined,
        secret_access_key: secretAccessKey || undefined,
      });
      setReceipt(res);
      const latestCfg = await refreshStatus(vaultId);
      onSyncCompleted(latestCfg);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sync failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="aim-modal-backdrop" onClick={handleClose} role="dialog" aria-modal="true">
      <div
        className="aim-dialog-card"
        style={{ width: "min(760px, 95vw)" }}
        onClick={(e) => e.stopPropagation()}
        data-testid="sync-modal"
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "12px 18px",
            borderBottom: "1px solid var(--aim-border)",
          }}
        >
          <span className="aim-section-label" style={{ marginBottom: 0 }}>
            <Cloud size={14} />
            <span>ZERO-PAYWALL MULTI-DEVICE SYNC ($0 FOREVER · E2EE)</span>
          </span>
          <MatrixButton label="DONE" variant="primary" onClick={handleClose} />
        </div>

        <div className="aim-dialog-body">
          {/* Status & Offline Draft Strip */}
          <div className="aim-sync-status-bar">
            <span className="aim-fm-kv">
              <span className="aim-fm-key">device:</span>
              <span>{status?.device_id || cfg.device_id}</span>
            </span>
            <span className="aim-fm-kv">
              <span className="aim-fm-key">tracked:</span>
              <span>{status?.tracked_files ?? 0} notes</span>
            </span>
            <span className="aim-fm-kv">
              <span className="aim-fm-key">last sync:</span>
              <span>{status?.last_sync_iso || "never"}</span>
            </span>
            {hasAnyStoredSecret && (
              <span className="aim-provenance-pill" data-testid="keyring-saved-badge">
                <ShieldCheck size={12} />
                <span>OS KEYRING UNLOCKED</span>
              </span>
            )}
            {offlineDrafts.length > 0 && (
              <MatrixButton
                label={`FLUSH QUEUE (${offlineDrafts.length})`}
                variant="primary"
                icon={<UploadCloud size={13} />}
                onClick={onFlushOfflineQueue}
              />
            )}
          </div>

          {/* Mode Switcher: Effortless 1-Click Pairing vs Full Power-User Controls */}
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", gap: 8 }}>
              <MatrixChip
                label="⚡ EASY PAIR (1-CLICK)"
                selected={uiTab === "easy"}
                onClick={() => setUiTab("easy")}
              />
              <MatrixChip
                label="🛠️ POWER USER (S3 / R2 / NAS / GIT)"
                selected={uiTab === "advanced"}
                onClick={() => setUiTab("advanced")}
              />
            </div>

            {hasAnyStoredSecret && (
              <MatrixButton
                label="FORGET SAVED KEYS"
                variant="ghost"
                icon={<Trash2 size={12} />}
                onClick={handleForgetCredentials}
              />
            )}
          </div>

          {/* Background Auto-Sync & OS Keyring Controls (Shared across both modes) */}
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: 12,
              alignItems: "center",
              justifyContent: "space-between",
              padding: "9px 12px",
              borderRadius: 10,
              background: "var(--aim-card)",
              border: "1px solid var(--aim-border-strong)",
            }}
          >
            <label className="aim-task-row" style={{ margin: 0 }}>
              <input
                type="checkbox"
                checked={Boolean(cfg.auto_sync_enabled)}
                onChange={(e) => setCfg({ ...cfg, auto_sync_enabled: e.target.checked })}
              />
              <span>
                <strong>Auto-Sync in Background</strong> (after saving notes &amp; every{" "}
                {(cfg.auto_sync_interval_sec || 120) / 60} min)
              </span>
            </label>

            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <select
                aria-label="Auto-Sync Interval"
                className="aim-vault-select"
                value={cfg.auto_sync_interval_sec ?? 120}
                onChange={(e) =>
                  setCfg({ ...cfg, auto_sync_interval_sec: Number(e.target.value) || 120 })
                }
              >
                <option value={60}>Every 1 min</option>
                <option value={120}>Every 2 min</option>
                <option value={300}>Every 5 min</option>
                <option value={900}>Every 15 min</option>
              </select>

              {storedSecrets.keyring_available && (
                <label className="aim-task-row" style={{ margin: 0 }} title="Encrypted via Windows Credential Manager / Linux SecretService / macOS Keychain">
                  <input
                    type="checkbox"
                    checked={rememberSecrets}
                    onChange={(e) => setRememberSecrets(e.target.checked)}
                  />
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                    <KeyRound size={12} color="var(--aim-accent)" />
                    <span>Save keys in OS Keyring</span>
                  </span>
                </label>
              )}
            </div>
          </div>

          {uiTab === "easy" ? (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(290px, 1fr))", gap: 12 }}>
              {/* Card 1: Connect to another device in 1 paste */}
              <div
                style={{
                  background: "var(--aim-card)",
                  border: "1px solid var(--aim-border-strong)",
                  borderRadius: 12,
                  padding: 14,
                  display: "flex",
                  flexDirection: "column",
                  gap: 10,
                }}
              >
                <div className="aim-section-label" style={{ marginBottom: 0 }}>
                  <Link2 size={13} />
                  <span>1. CONNECT TO ANOTHER DEVICE</span>
                </div>
                <span className="aim-empty-hint" style={{ margin: 0 }}>
                  Paste the <code>aimpair1:…</code> invite code generated on your Linux box, NAS host, or
                  second PC:
                </span>
                <input
                  type="text"
                  className="aim-input-field"
                  placeholder="Paste aimpair1:... pairing code here"
                  value={pasteCode}
                  onChange={(e) => setPasteCode(e.target.value)}
                />
                <input
                  type="password"
                  className="aim-input-field"
                  placeholder={
                    storedSecrets.has_passphrase
                      ? "✓ AIMENC1 Passphrase saved in OS Keyring (leave blank to reuse)"
                      : "AIMENC1 AES-256-GCM Encryption Passphrase"
                  }
                  value={passphrase}
                  onChange={(e) => setPassphrase(e.target.value)}
                />
                <MatrixButton
                  label={busy ? "PAIRING & SYNCING…" : "PAIR & SYNC NOW"}
                  variant="primary"
                  disabled={busy}
                  icon={<Zap size={13} />}
                  data-testid="easy-pair-submit-btn"
                  onClick={() => {
                    if (!cfg.auto_sync_enabled) {
                      setCfg((prev) => ({ ...prev, auto_sync_enabled: true }));
                    }
                    handlePairAndSync();
                  }}
                />
              </div>

              {/* Card 2: Generate a Pairing Invite + QR Code for this vault */}
              <div
                style={{
                  background: "var(--aim-card)",
                  border: "1px solid var(--aim-border-strong)",
                  borderRadius: 12,
                  padding: 14,
                  display: "flex",
                  flexDirection: "column",
                  gap: 10,
                }}
              >
                <div className="aim-section-label" style={{ marginBottom: 0 }}>
                  <QrCode size={13} />
                  <span>2. SHARE THIS VAULT (INVITE + QR)</span>
                </div>

                {netCandidates.length > 0 && (
                  <select
                    aria-label="Reachable Network Address"
                    className="aim-vault-select"
                    value={hostEndpoint}
                    onChange={(e) => setHostEndpoint(e.target.value)}
                  >
                    {netCandidates.map((c) => (
                      <option key={c.url} value={c.url}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                )}

                <input
                  type="text"
                  className="aim-input-field"
                  placeholder="Host URL (e.g. http://100.64.0.10:18765)"
                  value={hostEndpoint}
                  onChange={(e) => setHostEndpoint(e.target.value)}
                />

                <label className="aim-task-row" style={{ margin: 0 }}>
                  <input
                    type="checkbox"
                    checked={hostEncrypt}
                    onChange={(e) => setHostEncrypt(e.target.checked)}
                  />
                  <span>
                    <Lock size={11} color="var(--aim-accent)" style={{ marginRight: 4 }} />
                    Require <strong>AIMENC1 AES-256-GCM</strong> encryption
                  </span>
                </label>

                {hostEncrypt && (
                  <input
                    type="password"
                    className="aim-input-field"
                    placeholder={
                      storedSecrets.has_passphrase
                        ? "✓ Host Passphrase saved in OS Keyring"
                        : "Set Vault Encryption Passphrase (never embedded in QR)"
                    }
                    value={passphrase}
                    onChange={(e) => setPassphrase(e.target.value)}
                  />
                )}

                <div style={{ display: "flex", gap: 8 }}>
                  <MatrixButton
                    label="GENERATE INVITE & QR"
                    variant="outline"
                    disabled={busy}
                    icon={<QrCode size={13} />}
                    data-testid="generate-invite-btn"
                    onClick={handleGenerateInvite}
                  />
                  {status?.host_pairing?.active && (
                    <MatrixButton
                      label="REVOKE"
                      variant="ghost"
                      disabled={busy}
                      onClick={handleRevokeInvite}
                    />
                  )}
                </div>

                {isLoopbackBind && (
                  <span className="aim-empty-hint" style={{ margin: 0 }}>
                    Tip: Desktop mode binds strictly to <code>127.0.0.1</code> for single-PC privacy. To
                    accept incoming LAN/Tailscale peers on this machine, run{" "}
                    <code>aim-md serve --host 0.0.0.0 --port 18765</code> (with{" "}
                    <code>AIM_MD_API_TOKEN</code>).
                  </span>
                )}

                {generatedInvite && (
                  <div
                    style={{
                      display: "flex",
                      gap: 12,
                      alignItems: "center",
                      background: "var(--aim-card-active)",
                      border: "1px solid var(--aim-accent)",
                      borderRadius: 10,
                      padding: 10,
                    }}
                    data-testid="generated-invite-box"
                  >
                    <QrCodeSvg value={generatedInvite.pairing_code} pixelSize={124} />
                    <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 6 }}>
                      <span className="aim-line-badge">
                        PASSCODE SEPARATE · 256-BIT TOKEN ({generatedInvite.token_hint})
                      </span>
                      <input
                        type="text"
                        readOnly
                        className="aim-input-field"
                        value={generatedInvite.pairing_code}
                        aria-label="Generated Pairing Code"
                      />
                      <MatrixButton
                        label={copiedCode ? "COPIED!" : "COPY PAIRING CODE"}
                        variant="primary"
                        icon={copiedCode ? <Check size={12} /> : <Copy size={12} />}
                        onClick={() => {
                          navigator.clipboard?.writeText(generatedInvite.pairing_code).catch(() => {});
                          setCopiedCode(true);
                        }}
                      />
                    </div>
                  </div>
                )}
              </div>
            </div>
          ) : (
            /* Power-User Manual Transport Configuration */
            <>
              <div>
                <div className="aim-section-label">
                  <Wrench size={12} />
                  <span>SELECT SYNC TRANSPORT</span>
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                  <MatrixChip
                    label="LAN / TAILSCALE PEER"
                    selected={cfg.transport === "peer"}
                    onClick={() => setTransport("peer")}
                  />
                  <MatrixChip
                    label="WEBDAV (NAS / NEXTCLOUD)"
                    selected={cfg.transport === "webdav"}
                    onClick={() => setTransport("webdav")}
                  />
                  <MatrixChip
                    label="S3 / CLOUDFLARE R2"
                    selected={cfg.transport === "s3"}
                    onClick={() => setTransport("s3")}
                  />
                  <MatrixChip
                    label="GIT REPOSITORY"
                    selected={cfg.transport === "git"}
                    onClick={() => setTransport("git")}
                  />
                </div>
              </div>

              <div className="aim-sync-form">
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                  <input
                    type="text"
                    className="aim-input-field"
                    placeholder="This Device Tag (e.g. laptop, pixel)"
                    value={cfg.device_id}
                    onChange={(e) => setCfg({ ...cfg, device_id: e.target.value })}
                  />
                  {cfg.transport !== "git" && (
                    <input
                      type="text"
                      className="aim-input-field"
                      placeholder={
                        cfg.transport === "peer"
                          ? "Peer URL (e.g. http://100.64.0.2:18765)"
                          : cfg.transport === "webdav"
                          ? "WebDAV URL (https://nas.local/remote.php/dav/files/you/Vault)"
                          : "S3/R2 Endpoint (https://<acct>.r2.cloudflarestorage.com)"
                      }
                      value={cfg.endpoint}
                      onChange={(e) => setCfg({ ...cfg, endpoint: e.target.value })}
                    />
                  )}
                </div>

                {cfg.transport === "peer" && (
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <input
                      type="text"
                      className="aim-input-field"
                      placeholder="Peer Vault ID (e.g. personal-notes)"
                      value={cfg.peer_vault_id}
                      onChange={(e) => setCfg({ ...cfg, peer_vault_id: e.target.value })}
                    />
                    <input
                      type="password"
                      className="aim-input-field"
                      placeholder={
                        storedSecrets.has_peer_token
                          ? "✓ Peer Token saved in OS Keyring (leave blank to reuse)"
                          : "Peer Bearer Token"
                      }
                      value={authToken}
                      onChange={(e) => setAuthToken(e.target.value)}
                    />
                  </div>
                )}

                {cfg.transport === "webdav" && (
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <input
                      type="text"
                      className="aim-input-field"
                      placeholder={
                        storedSecrets.has_webdav_creds
                          ? "✓ WebDAV User saved in Keyring"
                          : "WebDAV Username"
                      }
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                    />
                    <input
                      type="password"
                      className="aim-input-field"
                      placeholder={
                        storedSecrets.has_webdav_creds
                          ? "✓ WebDAV Password saved in Keyring"
                          : "WebDAV App Password"
                      }
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                    />
                  </div>
                )}

                {cfg.transport === "s3" && (
                  <>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
                      <input
                        type="text"
                        className="aim-input-field"
                        placeholder="Bucket Name"
                        value={cfg.bucket}
                        onChange={(e) => setCfg({ ...cfg, bucket: e.target.value })}
                      />
                      <input
                        type="text"
                        className="aim-input-field"
                        placeholder="Key Prefix (aim-md)"
                        value={cfg.prefix}
                        onChange={(e) => setCfg({ ...cfg, prefix: e.target.value })}
                      />
                      <input
                        type="text"
                        className="aim-input-field"
                        placeholder="Region (auto / us-east-1)"
                        value={cfg.region}
                        onChange={(e) => setCfg({ ...cfg, region: e.target.value })}
                      />
                    </div>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                      <input
                        type="text"
                        className="aim-input-field"
                        placeholder={
                          storedSecrets.has_s3_creds
                            ? "✓ S3 Access Key saved in Keyring"
                            : "S3 Access Key ID"
                        }
                        value={accessKeyId}
                        onChange={(e) => setAccessKeyId(e.target.value)}
                      />
                      <input
                        type="password"
                        className="aim-input-field"
                        placeholder={
                          storedSecrets.has_s3_creds
                            ? "✓ S3 Secret Key saved in Keyring"
                            : "S3 Secret Access Key"
                        }
                        value={secretAccessKey}
                        onChange={(e) => setSecretAccessKey(e.target.value)}
                      />
                    </div>
                  </>
                )}

                {cfg.transport === "git" && (
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <input
                      type="text"
                      className="aim-input-field"
                      placeholder="Git Remote (origin)"
                      value={cfg.git_remote}
                      onChange={(e) => setCfg({ ...cfg, git_remote: e.target.value })}
                    />
                    <input
                      type="text"
                      className="aim-input-field"
                      placeholder="Git Branch (main)"
                      value={cfg.git_branch}
                      onChange={(e) => setCfg({ ...cfg, git_branch: e.target.value })}
                    />
                  </div>
                )}

                {cfg.transport !== "git" && (
                  <div className="aim-aimenc-box">
                    <label className="aim-task-row">
                      <input
                        type="checkbox"
                        checked={cfg.encrypt_aimenc1}
                        onChange={(e) => setCfg({ ...cfg, encrypt_aimenc1: e.target.checked })}
                      />
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                        <Lock size={13} color="var(--aim-accent)" />
                        <strong>AIMENC1 Client-Side AES-256-GCM Encryption</strong>
                        <span>(PBKDF2-HMAC-SHA256 210k · wire-compatible with aim-mobile-backup)</span>
                      </span>
                    </label>

                    {cfg.encrypt_aimenc1 && (
                      <input
                        type="password"
                        className="aim-input-field"
                        placeholder={
                          storedSecrets.has_passphrase
                            ? "✓ AIMENC1 Encryption Passphrase saved in OS Keyring (leave blank to reuse)"
                            : "AIMENC1 Encryption Passphrase"
                        }
                        value={passphrase}
                        onChange={(e) => setPassphrase(e.target.value)}
                      />
                    )}
                  </div>
                )}
              </div>
            </>
          )}

          {notice && (
            <div className="aim-sync-receipt" style={{ borderColor: "var(--aim-accent-secondary)" }}>
              {notice}
            </div>
          )}
          {error && <div className="aim-query-error">{error}</div>}

          {receipt && (
            <div className="aim-sync-receipt" data-testid="sync-receipt">
              <div className="aim-section-label" style={{ marginBottom: 4 }}>
                SYNC COMPLETE ({String(receipt.transport || cfg.transport).toUpperCase()})
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {receipt.pushed !== undefined && (
                  <span className="aim-fm-kv">pushed: {receipt.pushed}</span>
                )}
                {receipt.pulled !== undefined && (
                  <span className="aim-fm-kv">pulled: {receipt.pulled}</span>
                )}
                {receipt.merged !== undefined && (
                  <span className="aim-fm-kv">3-way merged: {receipt.merged}</span>
                )}
                {receipt.conflicts !== undefined && (
                  <span className="aim-fm-kv">conflict copies: {receipt.conflicts}</span>
                )}
                {receipt.committed !== undefined && (
                  <span className="aim-fm-kv">git committed: {String(receipt.committed)}</span>
                )}
                {receipt.encrypted && (
                  <span className="aim-provenance-pill">AIMENC1 AES-256-GCM</span>
                )}
              </div>
            </div>
          )}

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
            <span className="aim-empty-hint">
              Plain <code>.md</code> files stay on disk; concurrent edits merge via <code>diff3</code>;
              saved keys stay in OS Keyring.
            </span>
            <div style={{ display: "flex", gap: 8 }}>
              <MatrixButton label="SAVE SETTINGS" variant="outline" onClick={handleSaveConfig} />
              <MatrixButton
                label={busy ? "SYNCING…" : "SYNC NOW"}
                variant="primary"
                disabled={busy}
                icon={<RefreshCw size={13} />}
                onClick={handleRunSync}
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
