import React, { useState } from "react";
import { FolderOpen, Globe } from "lucide-react";
import { aimApi, PublishSiteResponse } from "../api/client";
import { AIM_THEME_LIST, AimThemeKey } from "../theme/themes";
import { FolderNavigator } from "./FolderNavigator";
import { MatrixButton } from "./MatrixControls";

export const PublishModal: React.FC<{
  open: boolean;
  vaultId: string | null;
  defaultTheme: AimThemeKey;
  onClose: () => void;
}> = ({ open, vaultId, defaultTheme, onClose }) => {
  const [siteTitle, setSiteTitle] = useState("A.I.M. MD Knowledge Base");
  const [outputDir, setOutputDir] = useState("");
  const [browseOpen, setBrowseOpen] = useState(false);
  const [filterTag, setFilterTag] = useState("");
  const [filterFolder, setFilterFolder] = useState("");
  const [publishAll, setPublishAll] = useState(false);
  const [theme, setTheme] = useState<AimThemeKey>(defaultTheme);
  const [busy, setBusy] = useState(false);
  const [receipt, setReceipt] = useState<PublishSiteResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!open || !vaultId) return null;

  const handleExport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!outputDir.trim()) return;
    setBusy(true);
    setError(null);
    setReceipt(null);
    try {
      const res = await aimApi.publishSite(vaultId, {
        output_dir: outputDir.trim(),
        site_title: siteTitle.trim() || "A.I.M. MD Knowledge Base",
        filter_tag: filterTag.trim() || null,
        filter_folder: filterFolder.trim() || null,
        default_theme: theme,
        publish_all: publishAll,
      });
      setReceipt(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Static site export failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="aim-modal-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <div
        className="aim-dialog-card"
        style={{ width: "min(620px, 94vw)" }}
        onClick={(e) => e.stopPropagation()}
        data-testid="publish-modal"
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
            <Globe size={14} />
            <span>STATIC SITE PUBLISHER ($0 OBSIDIAN PUBLISH REPLACEMENT)</span>
          </span>
          <MatrixButton label="DONE" variant="primary" onClick={onClose} />
        </div>

        <form className="aim-dialog-body" onSubmit={handleExport}>
          <input
            type="text"
            className="aim-input-field"
            placeholder="Published Site Title"
            value={siteTitle}
            onChange={(e) => setSiteTitle(e.target.value)}
            required
          />

          <div style={{ display: "grid", gridTemplateColumns: "1fr auto", gap: 6 }}>
            <input
              type="text"
              className="aim-input-field"
              placeholder="Target Output Directory (outside vault root, e.g. C:\Sites\public-wiki)"
              value={outputDir}
              onChange={(e) => setOutputDir(e.target.value)}
              required
            />
            <MatrixButton
              label={browseOpen ? "HIDE FOLDERS" : "BROWSE…"}
              variant="outline"
              icon={<FolderOpen size={13} />}
              onClick={() => setBrowseOpen((o) => !o)}
            />
          </div>

          {browseOpen && (
            <FolderNavigator
              initialPath={outputDir}
              selectedPath={outputDir}
              onSelectFolder={(folderPath) => setOutputDir(folderPath)}
            />
          )}

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
            <input
              type="text"
              className="aim-input-field"
              placeholder="Optional #tag (e.g. publish)"
              value={filterTag}
              onChange={(e) => setFilterTag(e.target.value)}
            />
            <input
              type="text"
              className="aim-input-field"
              placeholder="Optional Folder (e.g. Docs)"
              value={filterFolder}
              onChange={(e) => setFilterFolder(e.target.value)}
            />
            <select
              aria-label="Default Static Site Theme"
              className="aim-vault-select"
              value={theme}
              onChange={(e) => setTheme(e.target.value as AimThemeKey)}
            >
              {AIM_THEME_LIST.map((t) => (
                <option key={t.key} value={t.key}>
                  {t.label}
                </option>
              ))}
            </select>
          </div>

          <label className="aim-task-row">
            <input
              type="checkbox"
              checked={publishAll}
              onChange={(e) => setPublishAll(e.target.checked)}
            />
            <span>
              Export all notes without requiring <code>publish: true</code> frontmatter (notes with{" "}
              <code>publish: false</code> are always excluded)
            </span>
          </label>

          {error && <div className="aim-query-error">{error}</div>}

          {receipt && (
            <div className="aim-sync-receipt" data-testid="publish-receipt">
              <div className="aim-section-label" style={{ marginBottom: 4 }}>
                EXPORTED {receipt.exported_notes} NOTES
              </div>
              <div style={{ fontFamily: "var(--font-mono)", fontSize: 11.5 }}>
                {receipt.index_html}
              </div>
            </div>
          )}

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span className="aim-empty-hint">
              Includes client-side search, backlinks, and all 6 canonical themes.
            </span>
            <MatrixButton
              label={busy ? "EXPORTING…" : "EXPORT STATIC SITE"}
              variant="primary"
              type="submit"
              disabled={busy}
              onClick={() => {}}
            />
          </div>
        </form>
      </div>
    </div>
  );
};
