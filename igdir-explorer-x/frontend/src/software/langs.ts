import { python } from "@codemirror/lang-python";
import { type StreamParser, StreamLanguage } from "@codemirror/language";
import type { Extension } from "@codemirror/state";

export type Lang = "python" | "yaml" | "toml" | "xml" | "json" | "cpp" | "text";

export function langOf(path: string): Lang {
  const end = path.slice(path.lastIndexOf(".") + 1);
  return end === "py" ? "python" : end === "yaml" || end === "yml" ? "yaml" : end === "xml" ? "xml" : end === "json" ? "json" : end === "toml" ? "toml" : /^(cpp|h|hpp|c)$/.test(end) ? "cpp" : "text";
}

const STRING = /^"(?:[^"\\]|\\.)*"?|^'(?:[^'\\]|\\.)*'?/;
const NUMBER = /^-?(?:0x[\da-f]+|\d+\.?\d*(?:e[+-]?\d+)?)(?![\w.])/i;

const yaml: StreamParser<unknown> = {
  token(s) {
    if (s.eatSpace()) return null;
    if (s.match(/^#.*/)) return "comment";
    if (s.match(/^[\w./~$-]+(?=\s*:(?:\s|$))/)) return "propertyName";
    if (s.match(STRING)) return "string";
    if (s.match(NUMBER)) return "number";
    if (s.match(/^(?:true|false|null)\b/)) return "atom";
    if (s.match(/^[-:,[\]{}]/)) return "punctuation";
    if (!s.match(/^[^\s,[\]{}#:]+/)) s.next();
    return null;
  },
};
const toml: StreamParser<unknown> = {
  token(s) {
    if (s.eatSpace()) return null;
    if (s.match(/^#.*/)) return "comment";
    if (s.sol() && s.match(/^\[.*\]/)) return "heading";
    if (s.match(/^[\w.-]+(?=\s*=)/)) return "propertyName";
    if (s.match(STRING)) return "string";
    if (s.match(NUMBER)) return "number";
    if (s.match(/^(?:true|false)\b/)) return "atom";
    s.next();
    return null;
  },
};
const json: StreamParser<unknown> = {
  token(s) {
    if (s.eatSpace()) return null;
    if (s.match(/^"(?:[^"\\]|\\.)*"(?=\s*:)/)) return "propertyName";
    if (s.match(STRING)) return "string";
    if (s.match(NUMBER)) return "number";
    if (s.match(/^(?:true|false|null)\b/)) return "atom";
    s.next();
    return "punctuation";
  },
};
const xml: StreamParser<{ tag: boolean; note: boolean }> = {
  startState: () => ({ tag: false, note: false }),
  token(s, q) {
    if (q.note) {
      if (s.match(/^.*?-->/)) q.note = false;
      else s.skipToEnd();
      return "comment";
    }
    if (s.match(/^<!--/)) {
      q.note = true;
      return "comment";
    }
    if (s.eatSpace()) return null;
    if (s.match(/^<[/?]?[\w:.-]+/)) {
      q.tag = true;
      return "tagName";
    }
    if (q.tag) {
      if (s.match(/^[/?]?>/)) {
        q.tag = false;
        return "tagName";
      }
      if (s.match(/^[\w:.-]+(?=\s*=)/)) return "propertyName";
      if (s.match(STRING)) return "string";
    }
    s.next();
    return null;
  },
};
const CPP = /^(?:alignas|auto|bool|break|case|char|class|const|constexpr|continue|default|do|double|else|enum|explicit|extern|false|float|for|if|inline|int|int8_t|int16_t|int32_t|int64_t|long|namespace|new|noexcept|nullptr|operator|private|public|return|short|signed|size_t|sizeof|static|static_cast|struct|switch|template|this|true|typename|uint8_t|uint16_t|uint32_t|uint64_t|union|unsigned|using|virtual|void|volatile|while)\b/;
const cpp: StreamParser<{ note: boolean }> = {
  startState: () => ({ note: false }),
  token(s, q) {
    if (q.note) {
      if (s.match(/^.*?\*\//)) q.note = false;
      else s.skipToEnd();
      return "comment";
    }
    if (s.sol() && s.match(/^\s*#\s*\w+/)) return "meta";
    if (s.eatSpace()) return null;
    if (s.match(/^\/\/.*/)) return "comment";
    if (s.match(/^\/\*/)) {
      q.note = true;
      return "comment";
    }
    if (s.match(STRING)) return "string";
    if (s.match(/^-?(?:0x[\da-f']+|\d[\d']*\.?\d*(?:e[+-]?\d+)?)[ful]*/i)) return "number";
    if (s.match(CPP)) return "keyword";
    if (s.match(/^[A-Za-z_]\w*(?=\s*\()/)) return "variableName.function";
    if (s.match(/^[A-Za-z_]\w*/)) return null;
    s.next();
    return null;
  },
};

const TABLE: Record<Lang, () => Extension> = {
  python,
  yaml: () => StreamLanguage.define(yaml),
  toml: () => StreamLanguage.define(toml),
  json: () => StreamLanguage.define(json),
  xml: () => StreamLanguage.define(xml),
  cpp: () => StreamLanguage.define(cpp),
  text: () => [],
};
export const language = (lang: Lang): Extension => TABLE[lang]();
