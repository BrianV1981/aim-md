import React, { useEffect, useState } from "react";
import { Cloud, Lock, RefreshCw, UploadCloud } from "lucide-react";
import { aimApi, SyncRunResponse, SyncStatusResponse, SyncTargetConfig, SyncTransportKind } from "../api/client";
import { OfflineDraftEntry } from "../sync/offlineQueue";
import { MatrixButton, MatrixChip } from "./MatrixControls";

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
  device_id: "local-pwa",
};

export const SyncModal: React.FC<{
  open: boolean;
  vaultId: string | null;
  offlineDrafts: OfflineDraftEntry[];
  onClose: () => void;
  onFlushOfflineQueue: () => Promise<void>;
  onSyncCompleted: () => void;
}> = ({ open, vaultId, offlineDrafts, onClose, onFlushOfflineQueue, onSyncCompleted }) => {
  const [status, setStatus] = useState<SyncStatusResponse | null>(null);
  const [cfg, setCfg] = useState<SyncTargetConfig>(DEFAULT_CFG);
  const [passphrase, setPassphrase] = useState("");
  const [authToken, setAuthToken] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [accessKeyId, setAccessKeyId] = useState("");
  const [secretAccessKey, setSecretAccessKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [receipt, setReceipt] = useState<SyncRunResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const clearEphemeralSecrets = () => {
    setPassphrase("");
    setAuthToken("");
    setPassword("");
    setAccessKeyId("");
    setSecretAccessKey("");
  };

  const handleClose = () => {
    clearEphemeralSecrets();
    onClose();
  };

  useEffect(() => {
    if (!open) {
      clearEphemeralSecrets();
      return;
    }
    if (!vaultId) return;
    setError(null);
    setReceipt(null);
    aimApi
      .getSyncStatus(vaultId)
      .then((res) => {
        setStatus(res);
        setCfg({ ...DEFAULT_CFG, ...res.target_config });
      })
      .catch(() => {});
    return () => {
      clearEphemeralSecrets();
    };
  }, [open, vaultId]);

  if (!open || !vaultId) return null;

  const setTransport = (t: SyncTransportKind) => setCfg((prev) => ({ ...prev, transport: t }));

  const handleSaveConfig = async () => {
    setError(null);
    try {
      const saved = await aimApi.saveSyncConfig(vaultId, cfg);
      setCfg(saved.config);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save sync configuration");
    }
  };

  const handleRunSync = async () => {
    setBusy(true);
    setError(null);
    setReceipt(null);
    try {
      if (offlineDrafts.length > 0) {
        await onFlushOfflineQueue();
      }
      await aimApi.saveSyncConfig(vaultId, cfg);
      const res = await aimApi.runSync(vaultId, {
        ...cfg,
        passphrase: passphrase || undefined,
        auth_token: authToken || undefined,
        username: username || undefined,
        password: password || undefined,
        access_key_id: accessKeyId || undefined,
        secret_access_key: secretAccessKey || undefined,
      });
      setReceipt(res);
      const updatedStatus = await aimApi.getSyncStatus(vaultId);
      setStatus(updatedStatus);
      onSyncCompleted();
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
        style={{ width: "min(700px, 94vw)" }}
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
            <span>ZERO-PAYWALL MULTI-DEVICE SYNC ($0 FOREVER)</span>
          </span>
          <MatrixButton label="DONE" variant="primary" onClick={handleClose} />
        </div>

        <div className="aim-dialog-body">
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
            <span className="aim-fm-kv">
              <span className="aim-fm-key">offline queue:</span>
              <span>{offlineDrafts.length} drafts</span>
            </span>
            {offlineDrafts.length > 0 && (
              <MatrixButton
                label={`FLUSH QUEUE (${offlineDrafts.length})`}
                variant="primary"
                icon={<UploadCloud size={13} />}
                onClick={onFlushOfflineQueue}
              />
            )}
          </div>

          <div>
            <div className="aim-section-label">SELECT SYNC TRANSPORT</div>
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
                      ? "Peer URL (e.g. http://100.64.0.2:8765)"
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
                  placeholder="Peer Vault ID (e.g. aim-calendar)"
                  value={cfg.peer_vault_id}
                  onChange={(e) => setCfg({ ...cfg, peer_vault_id: e.target.value })}
                />
                <input
                  type="password"
                  className="aim-input-field"
                  placeholder="Optional Peer Bearer Token (in-memory only)"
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
                  placeholder="WebDAV Username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                />
                <input
                  type="password"
                  className="aim-input-field"
                  placeholder="WebDAV App Password (in-memory only)"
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
                    placeholder="S3 Access Key ID (in-memory only)"
                    value={accessKeyId}
                    onChange={(e) => setAccessKeyId(e.target.value)}
                  />
                  <input
                    type="password"
                    className="aim-input-field"
                    placeholder="S3 Secret Access Key (in-memory only)"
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

            {(cfg.transport === "webdav" || cfg.transport === "s3") && (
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
                    placeholder="AIMENC1 Encryption Passphrase (held in RAM only, never saved to disk)"
                    value={passphrase}
                    onChange={(e) => setPassphrase(e.target.value)}
                  />
                )}
              </div>
            )}
          </div>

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

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span className="aim-empty-hint">
              Derived <code>.aim-md/</code> indexes are strictly excluded; concurrent edits merge via{" "}
              <code>diff3</code>.
            </span>
            <div style={{ display: "flex", gap: 8 }}>
              <MatrixButton label="SAVE TARGET" variant="outline" onClick={handleSaveConfig} />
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
