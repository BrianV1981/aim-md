import React, { useEffect, useRef } from "react";
import { Annotation, Compartment, EditorState, RangeSetBuilder, Text } from "@codemirror/state";
import {
  Decoration,
  DecorationSet,
  EditorView,
  ViewPlugin,
  ViewUpdate,
  WidgetType,
  keymap,
  placeholder,
} from "@codemirror/view";
import { defaultKeymap, history, historyKeymap, indentWithTab } from "@codemirror/commands";
import { markdown, markdownLanguage } from "@codemirror/lang-markdown";
import { languages } from "@codemirror/language-data";
import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import { searchKeymap } from "@codemirror/search";
import { tags as lezerTags } from "@lezer/highlight";

const ExternalSyncAnnotation = Annotation.define<boolean>();

const enum LineKind {
  Normal = 0,
  FrontmatterDelim = 1,
  FrontmatterBody = 2,
  CodeFenceDelim = 3,
  CodeFenceBody = 4,
}

const FM_OPEN_RE = /^\ufeff?---[ \t]*$/;
const FM_CLOSE_RE = /^(?:---|\.\.\.)[ \t]*$/;
const FENCE_OPEN_RE = /^[ \t]{0,3}(`{3,}|~{3,})(.*)$/;
const FENCE_CLOSE_RE = /^[ \t]{0,3}(`{3,}|~{3,})[ \t]*$/;

/**
 * Computes lightweight line-level block state (YAML frontmatter + CommonMark
 * fenced code blocks matching fence character and minimum length) once per
 * document edit so viewport scrolling and cursor moves are O(visible lines).
 */
export function computeDocumentLineKinds(doc: Text): Uint8Array {
  const totalLines = doc.lines;
  const kinds = new Uint8Array(totalLines + 1);
  if (totalLines === 0) return kinds;

  let startLine = 1;
  if (FM_OPEN_RE.test(doc.line(1).text)) {
    const maxFmScan = Math.min(totalLines, 250);
    let closeLine = -1;
    for (let ln = 2; ln <= maxFmScan; ln++) {
      if (FM_CLOSE_RE.test(doc.line(ln).text)) {
        closeLine = ln;
        break;
      }
    }
    if (closeLine > 1) {
      kinds[1] = LineKind.FrontmatterDelim;
      for (let ln = 2; ln < closeLine; ln++) {
        kinds[ln] = LineKind.FrontmatterBody;
      }
      kinds[closeLine] = LineKind.FrontmatterDelim;
      startLine = closeLine + 1;
    }
  }

  let openFenceChar = "";
  let openFenceLen = 0;

  for (let ln = startLine; ln <= totalLines; ln++) {
    const text = doc.line(ln).text;
    if (!openFenceChar) {
      const m = FENCE_OPEN_RE.exec(text);
      if (m && !(m[1][0] === "`" && m[2].includes("`"))) {
        openFenceChar = m[1][0];
        openFenceLen = m[1].length;
        kinds[ln] = LineKind.CodeFenceDelim;
      }
    } else {
      const closeMatch = FENCE_CLOSE_RE.exec(text);
      if (closeMatch && closeMatch[1][0] === openFenceChar && closeMatch[1].length >= openFenceLen) {
        kinds[ln] = LineKind.CodeFenceDelim;
        openFenceChar = "";
        openFenceLen = 0;
      } else {
        kinds[ln] = LineKind.CodeFenceBody;
      }
    }
  }

  return kinds;
}

class TaskCheckboxWidget extends WidgetType {
  readonly checked: boolean;
  readonly bracketFrom: number;
  readonly bracketTo: number;

  constructor(checked: boolean, bracketFrom: number, bracketTo: number) {
    super();
    this.checked = checked;
    this.bracketFrom = bracketFrom;
    this.bracketTo = bracketTo;
  }

  eq(other: TaskCheckboxWidget): boolean {
    return (
      other.checked === this.checked &&
      other.bracketFrom === this.bracketFrom &&
      other.bracketTo === this.bracketTo
    );
  }

  toDOM(view: EditorView): HTMLElement {
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = this.checked;
    input.className = "cm-aim-task-checkbox";
    input.setAttribute("aria-label", "Toggle Markdown task");
    input.addEventListener("mousedown", (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (view.state.readOnly) return;
      const replacement = this.checked ? "[ ]" : "[x]";
      view.dispatch({
        changes: { from: this.bracketFrom, to: this.bracketTo, insert: replacement },
      });
    });
    return input;
  }

  ignoreEvent(): boolean {
    return true;
  }
}

const HEADING_LINE_RE = /^(#{1,6})\s+/;
const CALLOUT_LINE_RE = /^>\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION|[A-Z]+)\]/i;
const QUOTE_LINE_RE = /^>\s?/;
const TASK_LINE_RE = /^(\s*[-*+]\s+)(\[[ xX/\-]\])(\s+)/;
const WIKILINK_INLINE_RE = /(!?)\[\[([^\]|#\n]+)(?:#([^\]|\n]+))?(?:\|([^\]\n]+))?\]\]/g;
const TAG_INLINE_RE = /(?:^|[\s(\[{])(#[A-Za-z][A-Za-z0-9_/\-]*)/g;

function buildLiveDecorations(view: EditorView, lineKinds: Uint8Array): DecorationSet {
  const builder = new RangeSetBuilder<Decoration>();
  const doc = view.state.doc;
  if (doc.lines === 0) return builder.finish();

  const sel = view.state.selection.main;
  const activeStartLine = doc.lineAt(sel.from).number;
  const activeEndLine = doc.lineAt(sel.to).number;

  const ranges =
    view.visibleRanges.length > 0 ? view.visibleRanges : [{ from: 0, to: doc.length }];
  let lastProcessedLine = 0;

  for (const range of ranges) {
    const firstLine = Math.max(lastProcessedLine + 1, doc.lineAt(range.from).number);
    const endLine = doc.lineAt(range.to).number;

    for (let lineNo = firstLine; lineNo <= endLine; lineNo++) {
      lastProcessedLine = lineNo;
      const line = doc.line(lineNo);
      const kind = lineKinds[lineNo] ?? LineKind.Normal;

      if (kind === LineKind.FrontmatterDelim) {
        builder.add(line.from, line.from, Decoration.line({ class: "cm-aim-frontmatter-delim" }));
        continue;
      }
      if (kind === LineKind.FrontmatterBody) {
        builder.add(line.from, line.from, Decoration.line({ class: "cm-aim-frontmatter-line" }));
        continue;
      }
      if (kind === LineKind.CodeFenceDelim) {
        builder.add(line.from, line.from, Decoration.line({ class: "cm-aim-codefence-line" }));
        continue;
      }
      if (kind === LineKind.CodeFenceBody) {
        builder.add(line.from, line.from, Decoration.line({ class: "cm-aim-codeblock-line" }));
        continue;
      }

      const text = line.text;
      const cursorOnLine = lineNo >= activeStartLine && lineNo <= activeEndLine;

      const hMatch = HEADING_LINE_RE.exec(text);
      if (hMatch) {
        const level = Math.min(6, hMatch[1].length);
        builder.add(line.from, line.from, Decoration.line({ class: `cm-aim-h${level}` }));
      } else if (CALLOUT_LINE_RE.test(text)) {
        const calloutKind = (CALLOUT_LINE_RE.exec(text)?.[1] || "note").toLowerCase();
        builder.add(
          line.from,
          line.from,
          Decoration.line({ class: `cm-aim-callout cm-aim-callout-${calloutKind}` })
        );
      } else if (QUOTE_LINE_RE.test(text)) {
        builder.add(line.from, line.from, Decoration.line({ class: "cm-aim-blockquote" }));
      }

      // Collect inline decorations in strictly ascending offset order
      const inlineDecos: Array<{ from: number; to: number; deco: Decoration }> = [];

      const taskMatch = TASK_LINE_RE.exec(text);
      if (taskMatch && !cursorOnLine) {
        const bracketStart = line.from + taskMatch[1].length;
        const bracketEnd = bracketStart + taskMatch[2].length;
        const checked = taskMatch[2].toLowerCase() === "[x]";
        inlineDecos.push({
          from: bracketStart,
          to: bracketEnd,
          deco: Decoration.replace({
            widget: new TaskCheckboxWidget(checked, bracketStart, bracketEnd),
          }),
        });
      }

      WIKILINK_INLINE_RE.lastIndex = 0;
      let wl: RegExpExecArray | null;
      while ((wl = WIKILINK_INLINE_RE.exec(text)) !== null) {
        const start = line.from + wl.index;
        const end = start + wl[0].length;
        const target = wl[2].trim();
        inlineDecos.push({
          from: start,
          to: end,
          deco: Decoration.mark({
            class: "cm-aim-wikilink",
            attributes: {
              "data-wikilink": target,
              title: `Open [[${target}]] (Ctrl/Cmd+Click or Double-Click; Tap on Touch/Read-Only)`,
            },
          }),
        });
      }

      TAG_INLINE_RE.lastIndex = 0;
      let tm: RegExpExecArray | null;
      while ((tm = TAG_INLINE_RE.exec(text)) !== null) {
        const tagStr = tm[1];
        const tagOffsetInMatch = tm[0].lastIndexOf(tagStr);
        const start = line.from + tm.index + tagOffsetInMatch;
        const end = start + tagStr.length;
        const overlapsLink = inlineDecos.some((d) => !(end <= d.from || start >= d.to));
        if (!overlapsLink) {
          inlineDecos.push({
            from: start,
            to: end,
            deco: Decoration.mark({ class: "cm-aim-tag" }),
          });
        }
      }

      inlineDecos.sort((a, b) => a.from - b.from || a.to - b.to);
      for (const item of inlineDecos) {
        builder.add(item.from, item.to, item.deco);
      }
    }
  }

  return builder.finish();
}

const livePreviewPlugin = ViewPlugin.fromClass(
  class {
    decorations: DecorationSet;
    lineKinds: Uint8Array;
    constructor(view: EditorView) {
      this.lineKinds = computeDocumentLineKinds(view.state.doc);
      this.decorations = buildLiveDecorations(view, this.lineKinds);
    }
    update(update: ViewUpdate) {
      if (update.docChanged) {
        this.lineKinds = computeDocumentLineKinds(update.view.state.doc);
      }
      if (update.docChanged || update.selectionSet || update.viewportChanged) {
        this.decorations = buildLiveDecorations(update.view, this.lineKinds);
      }
    }
  },
  {
    decorations: (v) => v.decorations,
  }
);

const aimHighlightStyle = HighlightStyle.define([
  { tag: lezerTags.heading1, fontWeight: "800" },
  { tag: lezerTags.heading2, fontWeight: "700" },
  { tag: lezerTags.heading3, fontWeight: "700" },
  { tag: lezerTags.strong, fontWeight: "700", color: "var(--aim-text)" },
  { tag: lezerTags.emphasis, fontStyle: "italic" },
  { tag: lezerTags.monospace, fontFamily: "'JetBrains Mono', monospace", color: "var(--aim-accent-secondary)" },
  { tag: lezerTags.link, color: "var(--aim-accent)" },
  { tag: lezerTags.url, color: "var(--aim-accent-secondary)" },
  { tag: lezerTags.meta, color: "var(--aim-text-muted)" },
  { tag: lezerTags.quote, color: "var(--aim-text-secondary)" },
]);

const aimEditorTheme = EditorView.theme({
  "&": {
    height: "100%",
    backgroundColor: "transparent",
    color: "var(--aim-text)",
    fontSize: "14.5px",
    fontFamily: "'Inter', system-ui, sans-serif",
  },
  ".cm-scroller": {
    overflow: "auto",
    padding: "18px 28px 64px 28px",
    lineHeight: "1.7",
  },
  ".cm-content": {
    caretColor: "var(--aim-accent)",
    maxWidth: "820px",
    margin: "0 auto",
  },
  ".cm-cursor, .cm-dropCursor": {
    borderLeftColor: "var(--aim-accent)",
    borderLeftWidth: "2px",
  },
  "&.cm-focused .cm-selectionBackground, ::selection": {
    backgroundColor: "var(--aim-card-active) !important",
  },
  ".cm-activeLine": {
    backgroundColor: "rgba(128, 128, 128, 0.05)",
    borderRadius: "4px",
  },
  ".cm-gutters": {
    display: "none",
  },
});

export const CodeMirrorEditor: React.FC<{
  notePath: string;
  value: string;
  readOnly?: boolean;
  jumpToLine?: { line: number; nonce: number } | null;
  onChange: (next: string) => void;
  onSaveShortcut: () => void;
  onOpenWikilink: (target: string) => void;
}> = ({
  notePath,
  value,
  readOnly = false,
  jumpToLine,
  onChange,
  onSaveShortcut,
  onOpenWikilink,
}) => {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const viewRef = useRef<EditorView | null>(null);
  const readOnlyCompartment = useRef(new Compartment());
  const callbacksRef = useRef({ onChange, onSaveShortcut, onOpenWikilink });
  callbacksRef.current = { onChange, onSaveShortcut, onOpenWikilink };

  useEffect(() => {
    if (!hostRef.current) return;

    const state = EditorState.create({
      doc: value,
      extensions: [
        history(),
        EditorView.lineWrapping,
        readOnlyCompartment.current.of(EditorState.readOnly.of(readOnly)),
        markdown({ base: markdownLanguage, codeLanguages: languages }),
        syntaxHighlighting(aimHighlightStyle),
        aimEditorTheme,
        livePreviewPlugin,
        placeholder("Write plain UTF-8 Markdown… Use [[Note Name]], #tags, > [!NOTE], and - [ ] tasks."),
        keymap.of([
          {
            key: "Mod-s",
            run: () => {
              callbacksRef.current.onSaveShortcut();
              return true;
            },
          },
          indentWithTab,
          ...defaultKeymap,
          ...historyKeymap,
          ...searchKeymap,
        ]),
        EditorView.domEventHandlers({
          click: (event, view) => {
            const targetEl = (event.target as HTMLElement | null)?.closest?.("[data-wikilink]");
            if (targetEl) {
              const linkTarget = targetEl.getAttribute("data-wikilink");
              const isCoarsePointer =
                typeof window !== "undefined" &&
                (window.matchMedia?.("(pointer: coarse)")?.matches === true ||
                  (event as unknown as PointerEvent).pointerType === "touch");
              if (
                linkTarget &&
                (event.ctrlKey || event.metaKey || view.state.readOnly || isCoarsePointer)
              ) {
                event.preventDefault();
                callbacksRef.current.onOpenWikilink(linkTarget);
                return true;
              }
            }
            return false;
          },
          dblclick: (event) => {
            const targetEl = (event.target as HTMLElement | null)?.closest?.("[data-wikilink]");
            const linkTarget = targetEl?.getAttribute("data-wikilink");
            if (linkTarget) {
              event.preventDefault();
              callbacksRef.current.onOpenWikilink(linkTarget);
              return true;
            }
            return false;
          },
        }),
        EditorView.updateListener.of((update) => {
          if (update.docChanged && !update.transactions.some((tr) => tr.annotation(ExternalSyncAnnotation))) {
            callbacksRef.current.onChange(update.state.doc.toString());
          }
        }),
      ],
    });

    const view = new EditorView({
      state,
      parent: hostRef.current,
    });
    viewRef.current = view;

    return () => {
      view.destroy();
      viewRef.current = null;
    };
    // Re-initialize editor cleanly whenever switching to a different notePath
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [notePath]);

  // Keep external disk reloads in sync while preserving cursor/selection via minimal diff
  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    const current = view.state.doc.toString();
    if (current === value) return;

    let prefix = 0;
    const minLen = Math.min(current.length, value.length);
    while (prefix < minLen && current.charCodeAt(prefix) === value.charCodeAt(prefix)) {
      prefix++;
    }
    let suffix = 0;
    while (
      suffix < minLen - prefix &&
      current.charCodeAt(current.length - 1 - suffix) === value.charCodeAt(value.length - 1 - suffix)
    ) {
      suffix++;
    }

    const prevSel = view.state.selection.main;
    const clampPos = (pos: number): number => {
      if (pos <= prefix) return pos;
      const oldChangedEnd = current.length - suffix;
      const newChangedEnd = value.length - suffix;
      if (pos >= oldChangedEnd) {
        return Math.max(0, Math.min(value.length, newChangedEnd + (pos - oldChangedEnd)));
      }
      return Math.max(0, Math.min(value.length, pos));
    };

    view.dispatch({
      changes: {
        from: prefix,
        to: current.length - suffix,
        insert: value.slice(prefix, value.length - suffix),
      },
      selection: {
        anchor: clampPos(prevSel.anchor),
        head: clampPos(prevSel.head),
      },
      annotations: ExternalSyncAnnotation.of(true),
    });
  }, [value]);

  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    view.dispatch({
      effects: readOnlyCompartment.current.reconfigure(EditorState.readOnly.of(readOnly)),
    });
  }, [readOnly]);

  useEffect(() => {
    const view = viewRef.current;
    if (!view || !jumpToLine) return;
    const targetLineNo = Math.max(1, Math.min(view.state.doc.lines, jumpToLine.line));
    const line = view.state.doc.line(targetLineNo);
    view.dispatch({
      selection: { anchor: line.from },
      effects: EditorView.scrollIntoView(line.from, { y: "start" }),
    });
    view.focus();
  }, [jumpToLine]);

  return <div ref={hostRef} className="aim-cm-host" data-testid="codemirror-editor" />;
};
