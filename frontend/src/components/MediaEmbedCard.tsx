import React, { useEffect, useRef, useState } from "react";
import { Bookmark, Camera, MapPin, Mic, ShieldCheck } from "lucide-react";
import { aimApi, MediaInspectResponse, resolveAimMdMediaUrl } from "../api/client";

const AUDIO_EXT_RE = /\.(m4a|ogg|opus|flac|mp3|wav|amr|aac|webm)$/i;
const IMAGE_EXT_RE = /\.(jpg|jpeg|png|webp|gif|svg|bmp|avif|ico)$/i;
const NON_NOTE_ASSET_EXT_RE =
  /\.(m4a|ogg|opus|flac|mp3|wav|amr|aac|webm|jpg|jpeg|png|webp|gif|svg|bmp|avif|ico|mp4|mov|mkv|avi|pdf|zip|tar|gz|7z|csv|tsv|json|parquet|sqlite|db|woff|woff2|ttf|otf)$/i;

export function isMediaEmbedTarget(target: string): "audio" | "image" | null {
  const clean = target.trim().split("#")[0].split("|")[0].trim();
  if (AUDIO_EXT_RE.test(clean)) return "audio";
  if (IMAGE_EXT_RE.test(clean)) return "image";
  return null;
}

export function isNonNoteAssetTarget(target: string): boolean {
  const clean = target.trim().split("#")[0].split("|")[0].trim();
  return NON_NOTE_ASSET_EXT_RE.test(clean);
}

export const MediaEmbedCard: React.FC<{
  vaultId: string;
  target: string;
  sourceNotePath: string;
}> = ({ vaultId, target, sourceNotePath }) => {
  const [info, setInfo] = useState<MediaInspectResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeBookmarkMs, setActiveBookmarkMs] = useState<number | null>(null);
  const [expandedPhotoUrl, setExpandedPhotoUrl] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    aimApi
      .inspectMedia(vaultId, target, sourceNotePath)
      .then((res) => {
        if (!cancelled) {
          setInfo(res);
          setError(null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Media unavailable");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [vaultId, target, sourceNotePath]);

  const seekToBookmark = (offsetMs: number) => {
    setActiveBookmarkMs(offsetMs);
    const el = audioRef.current;
    if (!el) return;
    el.currentTime = Math.max(0, offsetMs / 1000);
    el.play().catch(() => {});
  };

  if (error) {
    return (
      <div className="aim-media-card aim-media-missing">
        <span>📎 Media missing: {target}</span>
      </div>
    );
  }

  if (!info) {
    return (
      <div className="aim-media-card">
        <span className="aim-empty-hint">Loading media {target}…</span>
      </div>
    );
  }

  if (info.kind === "image") {
    const imgSrc = resolveAimMdMediaUrl(info.stream_url) || info.stream_url;
    return (
      <figure className="aim-mms-figure" data-testid="mms-image-embed">
        <img
          src={imgSrc}
          alt={info.filename}
          className="aim-mms-img"
          loading="lazy"
          onClick={() => setExpandedPhotoUrl(imgSrc)}
        />
        <figcaption className="aim-mms-caption">{info.filename}</figcaption>
        {expandedPhotoUrl && (
          <div className="aim-modal-backdrop" onClick={() => setExpandedPhotoUrl(null)}>
            <img src={expandedPhotoUrl} alt={info.filename} className="aim-lightbox-img" />
          </div>
        )}
      </figure>
    );
  }

  const sc = info.sidecar;
  const audioSrc = resolveAimMdMediaUrl(info.stream_url) || info.stream_url;

  return (
    <div className="aim-media-card" data-testid="aim-recorder-player">
      <div className="aim-media-top">
        <div className="aim-media-title-row">
          <Mic size={15} className="aim-omni-icon" />
          <span className="aim-media-filename">
            {sc?.contact_name ? `${sc.contact_name} (${info.filename})` : info.filename}
          </span>
        </div>

        <div className="aim-media-badges">
          {sc && (
            <span className="aim-fm-kv">
              {sc.recorder.toUpperCase()} v{sc.schema_version} · {sc.codec.toUpperCase() || info.mime_type}
            </span>
          )}
          {sc?.integrity_verified === true && (
            <span className="aim-provenance-pill" title={`SHA-256 verified (${sc.sha256?.slice(0, 12)}…)`}>
              <ShieldCheck size={12} />
              <span>
                SHA-256 OK{sc.provenance ? ` · CHAIN #${sc.provenance.chain_seq}` : ""}
              </span>
            </span>
          )}
          {sc?.location && (
            <span
              className="aim-geotag-pill"
              title={`Lat ${sc.location.lat}, Lon ${sc.location.lon}`}
            >
              <MapPin size={12} />
              <span>
                {sc.location.label ||
                  `${sc.location.lat.toFixed(4)}, ${sc.location.lon.toFixed(4)}`}
              </span>
            </span>
          )}
        </div>
      </div>

      <audio
        ref={audioRef}
        controls
        preload="metadata"
        src={audioSrc}
        className="aim-audio-element"
      />

      {sc?.notes && <div className="aim-media-notes">{sc.notes}</div>}

      {sc && sc.bookmarks.length > 0 && (
        <div className="aim-bookmarks-section">
          <div className="aim-section-label" style={{ marginBottom: 6 }}>
            <Bookmark size={12} />
            <span>TIMESTAMP BOOKMARKS ({sc.bookmarks.length})</span>
          </div>
          <div className="aim-bookmarks-list">
            {sc.bookmarks.map((bm) => (
              <div
                key={`${bm.offset_ms}-${bm.label}`}
                className={`aim-bookmark-row ${activeBookmarkMs === bm.offset_ms ? "active" : ""}`}
              >
                <button
                  type="button"
                  className="aim-bookmark-seek-btn"
                  onClick={() => seekToBookmark(bm.offset_ms)}
                >
                  <span className="aim-bookmark-time">{bm.timestamp}</span>
                  <span className="aim-bookmark-label">{bm.label}</span>
                </button>
                {bm.photo_url && (
                  <button
                    type="button"
                    className="aim-bookmark-photo-btn"
                    onClick={() => setExpandedPhotoUrl(resolveAimMdMediaUrl(bm.photo_url))}
                    title="View timestamped evidence photo"
                  >
                    <Camera size={12} />
                    <img
                      src={resolveAimMdMediaUrl(bm.photo_url) || bm.photo_url}
                      alt={bm.label}
                      className="aim-bookmark-thumb"
                    />
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {expandedPhotoUrl && (
        <div className="aim-modal-backdrop" onClick={() => setExpandedPhotoUrl(null)}>
          <img src={expandedPhotoUrl} alt="Evidence attachment" className="aim-lightbox-img" />
        </div>
      )}
    </div>
  );
};

export const MmsPhotoStrip: React.FC<{
  vaultId: string;
  targets: string[];
  sourceNotePath: string;
}> = ({ vaultId, targets, sourceNotePath }) => {
  return (
    <div className="aim-mms-strip" data-testid="mms-photo-strip">
      {targets.map((t, idx) => (
        <MediaEmbedCard key={`${t}-${idx}`} vaultId={vaultId} target={t} sourceNotePath={sourceNotePath} />
      ))}
    </div>
  );
};
