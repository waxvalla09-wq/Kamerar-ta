import type { CompletionContext, CompletionResult } from "@codemirror/autocomplete";
import { indentWithTab } from "@codemirror/commands";
import { HighlightStyle, indentUnit, syntaxHighlighting } from "@codemirror/language";
import { Compartment, EditorState, type Extension, Prec, StateEffect, StateField } from "@codemirror/state";
import { Decoration, type DecorationSet, EditorView, hoverTooltip, keymap, tooltips } from "@codemirror/view";
import { tags as t } from "@lezer/highlight";
import { basicSetup } from "codemirror";
import { type Ref, useEffect, useImperativeHandle, useRef } from "react";
import { cx } from "@/lib/format";
import { type Lang, language } from "./langs";

export interface Command {
  name: string;
  call: string;
  doc: string;
}
export interface EditorHandle {
  insert: (text: string) => void;
  goTo: (line: number) => void;
}

const theme = EditorView.theme(
  {
    "&": { height: "100%", fontSize: "12.5px", backgroundColor: "transparent", color: "var(--color-ink)" },
    "&.cm-focused": { outline: "none" },
    ".cm-scroller": { fontFamily: "var(--font-mono)", lineHeight: "20px", overscrollBehavior: "contain" },
    ".cm-content": { padding: "10px 0", caretColor: "var(--color-cyan)" },
    ".cm-line": { padding: "0 14px 0 8px" },
    ".cm-cursor, .cm-dropCursor": { borderLeftColor: "var(--color-cyan)", borderLeftWidth: "2px" },
    ".cm-gutters": { backgroundColor: "transparent", color: "#4d6072", border: "none" },
    ".cm-lineNumbers .cm-gutterElement": { padding: "0 6px 0 12px", minWidth: "38px" },
    ".cm-activeLine": { backgroundColor: "rgb(169 216 245 / 0.045)" },
    ".cm-activeLineGutter": { backgroundColor: "transparent", color: "var(--color-soft)" },
    "&.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground, .cm-selectionBackground": { backgroundColor: "rgb(63 224 207 / 0.2)" },
    ".cm-selectionMatch": { backgroundColor: "rgb(169 216 245 / 0.13)" },
    "&.cm-focused .cm-matchingBracket": { backgroundColor: "rgb(63 224 207 / 0.18)", outline: "none" },
    ".cm-foldPlaceholder": { backgroundColor: "var(--color-raised)", border: "1px solid var(--color-line-strong)", color: "var(--color-soft)" },
    ".cm-tooltip": { backgroundColor: "var(--color-raised)", border: "1px solid var(--color-line-strong)", borderRadius: "5px", color: "var(--color-soft)", boxShadow: "0 12px 32px rgb(0 0 0 / 0.5)", overflow: "hidden" },
    ".cm-tooltip.cm-tooltip-autocomplete > ul": { fontFamily: "var(--font-mono)", maxHeight: "15em" },
    ".cm-tooltip.cm-tooltip-autocomplete > ul > li": { padding: "3px 10px" },
    ".cm-tooltip-autocomplete ul li[aria-selected]": { backgroundColor: "rgb(63 224 207 / 0.16)", color: "var(--color-ink)" },
    ".cm-completionDetail": { display: "inline-block", maxWidth: "270px", overflow: "hidden", textOverflow: "ellipsis", verticalAlign: "bottom", color: "var(--color-faint)", fontStyle: "normal", marginLeft: "1.2em" },
    ".cm-completionInfo": { padding: "8px 11px", maxWidth: "320px", fontFamily: "var(--font-sans)", fontSize: "12.5px", lineHeight: "18px" },
    ".cm-panels": { backgroundColor: "var(--color-raised)", color: "var(--color-ink)" },
    ".cm-panels.cm-panels-bottom": { borderTop: "1px solid var(--color-line-strong)" },
    ".cm-textfield": { backgroundColor: "var(--color-void)", border: "1px solid var(--color-line-strong)", borderRadius: "3px" },
    ".cm-button": { backgroundImage: "none", backgroundColor: "var(--color-plate)", border: "1px solid var(--color-line-strong)", borderRadius: "3px", color: "var(--color-ink)" },
    ".cm-searchMatch": { backgroundColor: "rgb(245 184 75 / 0.25)" },
    ".cm-searchMatch-selected": { backgroundColor: "rgb(245 184 75 / 0.5)" },
    ".cm-error-line": { backgroundColor: "rgb(255 107 97 / 0.14)", boxShadow: "inset 2px 0 0 var(--color-alert)" },
  },
  { dark: true },
);
const colors = HighlightStyle.define([
  { tag: t.comment, color: "#71879a" },
  { tag: [t.keyword, t.operatorKeyword, t.controlKeyword, t.definitionKeyword, t.moduleKeyword, t.meta], color: "#8db7ff" },
  { tag: [t.string, t.special(t.string)], color: "#93d6b3" },
  { tag: [t.number, t.bool, t.null, t.atom], color: "#e8ae83" },
  { tag: [t.propertyName, t.attributeName, t.tagName, t.heading], color: "#a9d8f5" },
  { tag: [t.definition(t.function(t.variableName)), t.definition(t.className), t.function(t.variableName)], color: "#f0e2b6" },
  { tag: [t.standard(t.variableName), t.self], color: "#c3b5fb" },
  { tag: [t.punctuation, t.operator, t.bracket], color: "#a3b6c5" },
]);
const PHRASES = {
  "Control character": "Denetim karakteri", "Folded lines": "Kapanan satırlar", "Unfolded lines": "Açılan satırlar", to: "-", "folded code": "kapalı kod", unfold: "aç", "Fold line": "Satırı kapat", "Unfold line": "Satırı aç",
  "Go to line": "Satıra git", go: "git", Find: "Bul", Replace: "Değiştir", next: "sonraki", previous: "önceki", all: "hepsi", "match case": "büyük küçük harf", "by word": "tam sözcük", regexp: "düzenli ifade",
  replace: "değiştir", "replace all": "hepsini değiştir", close: "kapat", "current match": "bu eşleşme", "replaced $ matches": "$ eşleşme değiştirildi", "replaced match on line $": "$. satırdaki eşleşme değiştirildi", "on line": "satır",
  Completions: "Öneriler", "Selection deleted": "Seçim silindi",
};

const setError = StateEffect.define<number | null>();
const errorField = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update(marks, tr) {
    let next = tr.docChanged ? Decoration.none : marks;
    for (const e of tr.effects)
      if (e.is(setError)) next = e.value && e.value <= tr.state.doc.lines ? Decoration.set([Decoration.line({ class: "cm-error-line" }).range(tr.state.doc.line(e.value).from)]) : Decoration.none;
    return next;
  },
  provide: (f) => EditorView.decorations.from(f),
});

/** `rover.` yazılınca komutlar, adının üstünde durulunca açıklaması çıkar */
function help(commands: Command[]): Extension {
  const all = new Map(commands.map((c) => [c.name, c]));
  const complete = (ctx: CompletionContext): CompletionResult | null => {
    const m = ctx.matchBefore(/\brover\.\w*/);
    if (!m) return null;
    return { from: m.from + 6, options: commands.map((c) => ({ label: c.name, type: "function", detail: c.call.slice(6 + c.name.length), info: c.doc })), validFor: /^\w*$/ };
  };
  return [
    EditorState.languageData.of(() => [{ autocomplete: complete }]),
    hoverTooltip((view, pos) => {
      const line = view.state.doc.lineAt(pos);
      for (const m of line.text.matchAll(/\brover\.(\w+)/g)) {
        const [a, b] = [line.from + m.index, line.from + m.index + m[0].length];
        const c = all.get(m[1]);
        if (pos < a || pos > b || !c) continue;
        return {
          pos: a,
          end: b,
          above: true,
          create: () => {
            const dom = document.createElement("div");
            dom.className = "cm-completionInfo";
            const head = dom.appendChild(document.createElement("div"));
            head.textContent = c.call;
            head.style.cssText = "font-family:var(--font-mono);color:var(--color-ink);margin-bottom:3px";
            dom.append(c.doc);
            return { dom };
          },
        };
      }
      return null;
    }),
  ];
}

export function Editor({
  docKey,
  value,
  onChange,
  lang,
  readOnly = false,
  errorLine = null,
  commands,
  onRun,
  onSave,
  label,
  className,
  ref,
}: {
  /** Değişince belge baştan açılır, geri alma geçmişi sıfırlanır */
  docKey: string;
  value: string;
  onChange?: (v: string) => void;
  lang: Lang;
  readOnly?: boolean;
  errorLine?: number | null;
  commands?: Command[];
  onRun?: () => void;
  onSave?: () => void;
  label: string;
  className?: string;
  ref?: Ref<EditorHandle>;
}) {
  const host = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  const lock = useRef(new Compartment());
  const now = useRef({ onChange, onRun, onSave, value });
  now.current = { onChange, onRun, onSave, value };

  useEffect(() => {
    const run = (f: "onRun" | "onSave") => () => (now.current[f]?.(), true);
    const state = EditorState.create({
      doc: now.current.value,
      extensions: [
        Prec.highest(keymap.of([{ key: "Mod-Enter", run: run("onRun") }, { key: "Mod-s", run: run("onSave") }])),
        basicSetup,
        keymap.of([indentWithTab]),
        language(lang),
        indentUnit.of(lang === "python" ? "    " : "  "),
        theme,
        syntaxHighlighting(colors),
        errorField,
        EditorState.phrases.of(PHRASES),
        EditorView.contentAttributes.of({ "aria-label": label }),
        lock.current.of(EditorState.readOnly.of(readOnly)),
        // Öneri kutusu düzenleyicinin kenarında kesilmesin
        tooltips({ parent: document.body }),
        commands ? help(commands) : [],
        EditorView.updateListener.of((u) => u.docChanged && now.current.onChange?.(u.state.doc.toString())),
      ],
    });
    if (view.current) view.current.setState(state);
    else view.current = new EditorView({ state, parent: host.current! });
  }, [docKey, lang, commands]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => {
    view.current?.destroy();
    view.current = null;
  }, []);
  useEffect(() => {
    const v = view.current;
    if (v && v.state.doc.toString() !== value) v.dispatch({ changes: { from: 0, to: v.state.doc.length, insert: value } });
  }, [value]);
  useEffect(() => view.current?.dispatch({ effects: lock.current.reconfigure(EditorState.readOnly.of(readOnly)) }), [readOnly, docKey]);
  useEffect(() => view.current?.dispatch({ effects: setError.of(errorLine) }), [errorLine, docKey]);

  useImperativeHandle(ref, () => ({
    insert(text) {
      const v = view.current!;
      v.dispatch(v.state.replaceSelection(text));
      v.focus();
    },
    goTo(line) {
      const v = view.current!;
      const at = v.state.doc.line(Math.min(Math.max(line, 1), v.state.doc.lines)).from;
      v.dispatch({ selection: { anchor: at }, effects: EditorView.scrollIntoView(at, { y: "center" }) });
      v.focus();
    },
  }));

  return <div ref={host} className={cx("min-h-0 overflow-hidden [&_.cm-editor]:h-full", className)} />;
}
