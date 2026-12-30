import React, { useEffect, useState } from "react";
import { aimApi } from "../api/client";
import {
  isMediaEmbedTarget,
  isNonNoteAssetTarget,
  MediaEmbedCard,
  MmsPhotoStrip,
} from "./MediaEmbedCard";
import {
  InteractiveTableBlock,
  parseGfmAlignments,
  splitGfmRow,
} from "./InteractiveTableBlock";
import { QueryBlockCard } from "./QueryBlockCard";

const NoteTransclusionCard: React.FC<{
  vaultId?: string | null;
  target: string;
  heading?: string;
  alias?: string;
  onOpenWikilink: (target: string) => void;
  onOpenNote?: (path: string) => void;
}> = ({ vaultId, target, heading, alias, onOpenWikilink, onOpenNote }) => {
  const [resolved, setResolved] = useState<{
    path: string;
    title: string;
    excerpt: string;
  } | null>(null);
  const [missing, setMissing] = useState(false);

  useEffect(() => {
    if (!vaultId) return;
    let cancelled = false;
    const candidate = /\.(md|markdown)$/i.test(target) ? target : `${target}.md`;
    aimApi
      .readNote(vaultId, candidate)
      .then((note) => {
        if (cancelled) return;
        const stripped = note.content
          .replace(/^\ufeff?---[ \t]*\r?\n[\s\S]*?\r?\n---[ \t]*(?:\r?\n|$)/, "")
          .trim();
        const lines = stripped.split(/\r?\n/).filter((l) => l.trim().length > 0);
        const excerpt = lines.slice(0, 6).join("\n");
        setResolved({
          path: note.path,
          title: note.title || target,
          excerpt: lines.length > 6 ? `${excerpt}\n…` : excerpt,
        });
        setMissing(false);
      })
      .catch(() => {
        if (!cancelled) {
          setResolved(null);
          setMissing(true);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [vaultId, target]);

  const label = alias || (heading ? `${resolved?.title || target} § ${heading}` : resolved?.title || target);

  return (
    <span className="aim-note-embed-card" data-testid="note-embed-card">
      <span className="aim-note-embed-header">
        <button
          type="button"
          className="aim-preview-wikilink"
          onClick={() => {
            if (resolved?.path && onOpenNote) {
              onOpenNote(resolved.path);
            } else {
              onOpenWikilink(target);
            }
          }}
        >
          📄 {label}
        </button>
        <span className="aim-line-badge">
          {resolved ? resolved.path : missing ? "EMBED (MISSING)" : "EMBED"}
        </span>
      </span>
      {resolved && resolved.excerpt && (
        <span className="aim-note-embed-excerpt">{resolved.excerpt}</span>
      )}
    </span>
  );
};

interface InlineRenderContext {
  onOpenWikilink: (target: string) => void;
  onOpenNote?: (path: string) => void;
  onOpenCanvas?: (canvasPath: string) => void;
  vaultId?: string | null;
  notePath?: string;
}

function renderInlineTokens(text: string, ctx: InlineRenderContext): React.ReactNode[] {
  const { onOpenWikilink, onOpenNote, vaultId, notePath } = ctx;
  const tokenRegex =
    /(!?\[\[[^\]]+\]\]|`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*|\[[^\]]+\]\([^)]+\)|(?:^|\s)#[A-Za-z][A-Za-z0-9_/\-]*)/g;
  const parts: React.ReactNode[] = [];
  let lastIdx = 0;
  let match: RegExpExecArray | null;

  while ((match = tokenRegex.exec(text)) !== null) {
    if (match.index > lastIdx) {
      parts.push(text.slice(lastIdx, match.index));
    }
    const raw = match[0];
    const key = `${match.index}-${raw}`;

    if (raw.startsWith("[[") || raw.startsWith("![[")) {
      const isEmbed = raw.startsWith("!");
      const inner = raw.slice(isEmbed ? 3 : 2, -2);
      const [targetAndHeading, alias] = inner.split("|");
      const [target, heading] = targetAndHeading.split("#");
      const trimmedTarget = target.trim();
      if (/\.canvas$/i.test(trimmedTarget)) {
        const label = alias || trimmedTarget;
        parts.push(
          <button
            key={key}
            type="button"
            className="aim-preview-wikilink"
            data-testid={isEmbed ? "canvas-embed-card" : undefined}
            onClick={() =>
              ctx.onOpenCanvas ? ctx.onOpenCanvas(trimmedTarget) : onOpenWikilink(trimmedTarget)
            }
          >
            🎨 {label}
          </button>
        );
      } else {
        const mediaKind = isEmbed ? isMediaEmbedTarget(trimmedTarget) : null;
        if (isEmbed && mediaKind) {
          if (vaultId) {
            parts.push(
              <MediaEmbedCard
                key={key}
                vaultId={vaultId}
                target={trimmedTarget}
                sourceNotePath={notePath || ""}
              />
            );
          } else {
            parts.push(
              <span key={key} className="aim-media-card aim-media-missing">
                📎 {alias || trimmedTarget}
              </span>
            );
          }
        } else if (isEmbed && isNonNoteAssetTarget(trimmedTarget)) {
          parts.push(
            <span key={key} className="aim-media-card aim-media-missing">
              📎 {alias || trimmedTarget}
            </span>
          );
        } else if (isEmbed) {
          parts.push(
            <NoteTransclusionCard
              key={key}
              vaultId={vaultId}
              target={trimmedTarget}
              heading={heading}
              alias={alias}
              onOpenWikilink={onOpenWikilink}
              onOpenNote={onOpenNote}
            />
          );
        } else {
          const label = alias || (heading ? `${target} § ${heading}` : target);
          parts.push(
            <button
              key={key}
              type="button"
              className="aim-preview-wikilink"
              onClick={() => onOpenWikilink(trimmedTarget)}
            >
              {`[[${label}]]`}
            </button>
          );
        }
      }
    } else if (raw.startsWith("`") && raw.endsWith("`")) {
      parts.push(
        <code key={key} className="aim-preview-inline-code">
          {raw.slice(1, -1)}
        </code>
      );
    } else if (raw.startsWith("**") && raw.endsWith("**")) {
      parts.push(<strong key={key}>{raw.slice(2, -2)}</strong>);
    } else if (raw.startsWith("*") && raw.endsWith("*")) {
      parts.push(<em key={key}>{raw.slice(1, -1)}</em>);
    } else if (raw.startsWith("[")) {
      const m = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(raw);
      if (m) {
        const href = m[2].trim();
        const isProtocolRelative = href.startsWith("//");
        const isInternalDaemonApi = /^\/(api|ws)(\/|$|\?)/i.test(href);
        const isRelativeMd =
          !isProtocolRelative &&
          !isInternalDaemonApi &&
          !/^[A-Za-z][A-Za-z0-9+.-]*:/i.test(href) &&
          /\.(md|markdown)(#.*)?$/i.test(href);

        if (isRelativeMd) {
          const mdTarget = href.split("#")[0].replace(/^\.\//, "");
          parts.push(
            <button
              key={key}
              type="button"
              className="aim-preview-wikilink"
              onClick={() => onOpenWikilink(mdTarget)}
            >
              {m[1]}
            </button>
          );
        } else {
          const isAllowedExternalOrAnchor =
            !isProtocolRelative &&
            !isInternalDaemonApi &&
            (/^(https?:\/\/|mailto:|#)/i.test(href) || (href.startsWith("/") && !href.startsWith("//")));
          if (isAllowedExternalOrAnchor) {
            parts.push(
              <a key={key} href={href} target="_blank" rel="noopener noreferrer">
                {m[1]}
              </a>
            );
          } else {
            parts.push(<span key={key}>{m[1]}</span>);
          }
        }
      } else {
        parts.push(raw);
      }
    } else if (raw.trimStart().startsWith("#")) {
      const leading = raw.startsWith(" ") ? " " : "";
      parts.push(
        <React.Fragment key={key}>
          {leading}
          <span className="aim-preview-tag">{raw.trimStart()}</span>
        </React.Fragment>
      );
    } else {
      parts.push(raw);
    }

    lastIdx = match.index + raw.length;
  }

  if (lastIdx < text.length) {
    parts.push(text.slice(lastIdx));
  }
  return parts;
}

export const MarkdownPreview: React.FC<{
  content: string;
  vaultId?: string | null;
  notePath?: string;
  readOnly?: boolean;
  onOpenWikilink: (target: string) => void;
  onOpenNote?: (path: string) => void;
  onOpenCanvas?: (canvasPath: string) => void;
  onToggleTaskLine: (lineNumber: number) => void;
  onToggleVaultTask?: (path: string, lineNumber: number) => void;
  onReplaceMarkdownLines?: (startLine: number, endLine: number, newBlock: string) => void;
}> = ({
  content,
  vaultId = null,
  notePath = "",
  readOnly = false,
  onOpenWikilink,
  onOpenNote,
  onOpenCanvas,
  onToggleTaskLine,
  onToggleVaultTask,
  onReplaceMarkdownLines,
}) => {
  const inlineCtx: InlineRenderContext = {
    onOpenWikilink,
    onOpenNote,
    onOpenCanvas,
    vaultId,
    notePath,
  };

  // Strip top YAML frontmatter block while tracking real 1-based line offsets
  let body = content;
  let lineOffset = 0;
  const fmMatch = /^\ufeff?---[ \t]*\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)/.exec(content);
  if (fmMatch) {
    body = content.slice(fmMatch[0].length);
    lineOffset = fmMatch[0].split("\n").length - 1;
  }

  const lines = body.split(/\r?\n/);
  const elements: React.ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const realLineNo = lineOffset + i + 1;

    if (!line.trim() || /^\s*<!--.*-->\s*$/.test(line)) {
      i++;
      continue;
    }

    // CommonMark fenced code block (matching fence character and minimum length)
    const fenceMatch = /^[ \t]{0,3}(`{3,}|~{3,})(.*)$/.exec(line);
    if (fenceMatch && !(fenceMatch[1][0] === "`" && fenceMatch[2].includes("`"))) {
      const fenceSeq = fenceMatch[1];
      const fenceChar = fenceSeq[0];
      const fenceLen = fenceSeq.length;
      const lang = fenceMatch[2].trim();
      const langLow = lang.toLowerCase();
      const codeLines: string[] = [];
      i++;
      while (i < lines.length) {
        const closeMatch = /^[ \t]{0,3}(`{3,}|~{3,})[ \t]*$/.exec(lines[i]);
        if (closeMatch && closeMatch[1][0] === fenceChar && closeMatch[1].length >= fenceLen) {
          break;
        }
        codeLines.push(lines[i]);
        i++;
      }
      i++;
      if ((langLow === "aim-query" || langLow === "dataview") && vaultId) {
        elements.push(
          <QueryBlockCard
            key={`query-${realLineNo}`}
            vaultId={vaultId}
            queryText={codeLines.join("\n")}
            syntax={langLow as "aim-query" | "dataview"}
            readOnly={readOnly}
            onOpenNote={(p) => (onOpenNote ? onOpenNote(p) : onOpenWikilink(p))}
            onToggleTask={(p, ln) =>
              onToggleVaultTask ? onToggleVaultTask(p, ln) : onToggleTaskLine(ln)
            }
          />
        );
      } else {
        elements.push(
          <div key={`code-${realLineNo}`} className="aim-preview-codeblock">
            {lang && <div className="aim-preview-codelang">{lang}</div>}
            <pre>
              <code>{codeLines.join("\n")}</code>
            </pre>
          </div>
        );
      }
      continue;
    }

    // Standalone MMS / photo gallery strip (2+ image embeds on one or consecutive lines)
    if (vaultId && /^(\s*!\[\[[^\]]+\]\]\s*)+$/.test(line)) {
      const extractEmbedTargets = (ln: string) =>
        Array.from(ln.matchAll(/!\[\[([^\]|#]+)(?:[^\]]*)\]\]/g)).map((m) => m[1].trim());
      const firstTargets = extractEmbedTargets(line);
      if (firstTargets.length > 0 && firstTargets.every((t) => isMediaEmbedTarget(t) === "image")) {
        const allImgTargets = [...firstTargets];
        let lookahead = i + 1;
        while (lookahead < lines.length && /^(\s*!\[\[[^\]]+\]\]\s*)+$/.test(lines[lookahead])) {
          const nextTargets = extractEmbedTargets(lines[lookahead]);
          if (nextTargets.length > 0 && nextTargets.every((t) => isMediaEmbedTarget(t) === "image")) {
            allImgTargets.push(...nextTargets);
            lookahead++;
          } else {
            break;
          }
        }
        i = lookahead;
        if (allImgTargets.length > 1) {
          elements.push(
            <MmsPhotoStrip
              key={`mms-${realLineNo}`}
              vaultId={vaultId}
              targets={allImgTargets}
              sourceNotePath={notePath}
            />
          );
        } else {
          elements.push(
            <MediaEmbedCard
              key={`img-${realLineNo}`}
              vaultId={vaultId}
              target={allImgTargets[0]}
              sourceNotePath={notePath}
            />
          );
        }
        continue;
      }
    }

    // Headings
    const hMatch = /^(#{1,6})\s+(.+)$/.exec(line);
    if (hMatch) {
      const lvl = hMatch[1].length;
      elements.push(
        React.createElement(
          `h${lvl}`,
          { key: `h-${realLineNo}`, className: `aim-preview-h${lvl}` },
          renderInlineTokens(hMatch[2], inlineCtx)
        )
      );
      i++;
      continue;
    }

    // Callout / blockquote
    if (line.trimStart().startsWith(">")) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trimStart().startsWith(">")) {
        quoteLines.push(lines[i].replace(/^\s*>\s?/, ""));
        i++;
      }
      const calloutHeader = /^\[!([A-Za-z]+)\]\s*(.*)$/.exec(quoteLines[0] || "");
      if (calloutHeader) {
        const kind = calloutHeader[1].toLowerCase();
        const title = calloutHeader[2] || calloutHeader[1].toUpperCase();
        elements.push(
          <div key={`callout-${realLineNo}`} className={`aim-callout-box aim-callout-${kind}`}>
            <div className="aim-callout-title">{renderInlineTokens(title, inlineCtx)}</div>
            {quoteLines.slice(1).map((ql, qIdx) => (
              <div key={qIdx} className="aim-callout-line">
                {renderInlineTokens(ql, inlineCtx)}
              </div>
            ))}
          </div>
        );
      } else {
        elements.push(
          <blockquote key={`q-${realLineNo}`} className="aim-preview-quote">
            {quoteLines.map((ql, qIdx) => (
              <div key={qIdx}>{renderInlineTokens(ql, inlineCtx)}</div>
            ))}
          </blockquote>
        );
      }
      continue;
    }

    // Markdown table
    if (line.includes("|") && i + 1 < lines.length && /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])) {
      const headers = splitGfmRow(line);
      const alignments = parseGfmAlignments(lines[i + 1]);
      const startRealLine = realLineNo;
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
        rows.push(splitGfmRow(lines[i]));
        i++;
      }
      const endRealLine = lineOffset + i;
      elements.push(
        <InteractiveTableBlock
          key={`tbl-${startRealLine}`}
          headers={headers}
          alignments={alignments}
          rows={rows}
          startLine={startRealLine}
          endLine={endRealLine}
          readOnly={readOnly}
          renderCellInline={(txt) => renderInlineTokens(txt, inlineCtx)}
          onWriteMarkdownLines={onReplaceMarkdownLines}
        />
      );
      continue;
    }

    // Task list item
    const taskMatch = /^(\s*)[-*+]\s+\[([ xX/\-])\]\s+(.+)$/.exec(line);
    if (taskMatch) {
      const checked = taskMatch[2].toLowerCase() === "x";
      elements.push(
        <div key={`task-${realLineNo}`} className="aim-preview-task">
          <input
            type="checkbox"
            checked={checked}
            disabled={readOnly}
            onChange={() => onToggleTaskLine(realLineNo)}
          />
          <span className={checked ? "aim-task-done" : ""}>
            {renderInlineTokens(taskMatch[3], inlineCtx)}
          </span>
        </div>
      );
      i++;
      continue;
    }

    // Bullet or numbered list item
    const listMatch = /^(\s*)(?:[-*+]|\d+\.)\s+(.+)$/.exec(line);
    if (listMatch) {
      elements.push(
        <div key={`li-${realLineNo}`} className="aim-preview-bullet">
          <span className="aim-bullet-dot">•</span>
          <span>{renderInlineTokens(listMatch[2], inlineCtx)}</span>
        </div>
      );
      i++;
      continue;
    }

    elements.push(
      <div key={`p-${realLineNo}`} className="aim-preview-p">
        {renderInlineTokens(line, inlineCtx)}
      </div>
    );
    i++;
  }

  return (
    <div className="aim-preview-pane" data-testid="markdown-preview">
      {elements}
    </div>
  );
};
