import React from "react";
import { isMediaEmbedTarget, MediaEmbedCard, MmsPhotoStrip } from "./MediaEmbedCard";
import { QueryBlockCard } from "./QueryBlockCard";

function renderInlineTokens(
  text: string,
  onOpenWikilink: (target: string) => void,
  vaultId?: string | null,
  notePath?: string
): React.ReactNode[] {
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
      const mediaKind = isEmbed ? isMediaEmbedTarget(trimmedTarget) : null;
      if (isEmbed && mediaKind && vaultId) {
        parts.push(
          <MediaEmbedCard
            key={key}
            vaultId={vaultId}
            target={trimmedTarget}
            sourceNotePath={notePath || ""}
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
            {isEmbed ? `📎 ${label}` : `[[${label}]]`}
          </button>
        );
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
  onToggleTaskLine: (lineNumber: number) => void;
  onToggleVaultTask?: (path: string, lineNumber: number) => void;
}> = ({
  content,
  vaultId = null,
  notePath = "",
  readOnly = false,
  onOpenWikilink,
  onOpenNote,
  onToggleTaskLine,
  onToggleVaultTask,
}) => {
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

    if (!line.trim()) {
      i++;
      continue;
    }

    // Fenced code block (or live aim-query / dataview block)
    const fenceMatch = /^[ \t]*(`{3,}|~{3,})(.*)$/.exec(line);
    if (fenceMatch) {
      const lang = fenceMatch[2].trim();
      const langLow = lang.toLowerCase();
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !/^[ \t]*(`{3,}|~{3,})/.test(lines[i])) {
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
          renderInlineTokens(hMatch[2], onOpenWikilink)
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
            <div className="aim-callout-title">{title}</div>
            {quoteLines.slice(1).map((ql, qIdx) => (
              <p key={qIdx}>{renderInlineTokens(ql, onOpenWikilink)}</p>
            ))}
          </div>
        );
      } else {
        elements.push(
          <blockquote key={`q-${realLineNo}`} className="aim-preview-quote">
            {quoteLines.map((ql, qIdx) => (
              <p key={qIdx}>{renderInlineTokens(ql, onOpenWikilink)}</p>
            ))}
          </blockquote>
        );
      }
      continue;
    }

    // Markdown table
    if (line.includes("|") && i + 1 < lines.length && /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])) {
      const parseRow = (r: string) =>
        r
          .trim()
          .replace(/^\|/, "")
          .replace(/\|$/, "")
          .split("|")
          .map((c) => c.trim());
      const headers = parseRow(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
        rows.push(parseRow(lines[i]));
        i++;
      }
      elements.push(
        <div key={`tbl-${realLineNo}`} className="aim-table-wrap">
          <table className="aim-preview-table">
            <thead>
              <tr>
                {headers.map((h, hIdx) => (
                  <th key={hIdx}>{renderInlineTokens(h, onOpenWikilink)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, rIdx) => (
                <tr key={rIdx}>
                  {r.map((cell, cIdx) => (
                    <td key={cIdx}>{renderInlineTokens(cell, onOpenWikilink)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // Task or bullet list item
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
            {renderInlineTokens(taskMatch[3], onOpenWikilink)}
          </span>
        </div>
      );
      i++;
      continue;
    }

    const listMatch = /^(\s*)[-*+]\s+(.+)$/.exec(line);
    if (listMatch) {
      elements.push(
        <div key={`li-${realLineNo}`} className="aim-preview-bullet">
          <span className="aim-bullet-dot">•</span>
          <span>{renderInlineTokens(listMatch[2], onOpenWikilink)}</span>
        </div>
      );
      i++;
      continue;
    }

    elements.push(
      <div key={`p-${realLineNo}`} className="aim-preview-p">
        {renderInlineTokens(line, onOpenWikilink, vaultId, notePath)}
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
