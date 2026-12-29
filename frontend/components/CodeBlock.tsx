"use client";

import type { CSSProperties, ReactNode } from "react";
import SyntaxHighlighter from "react-syntax-highlighter/dist/esm/prism-async-light";

const base: CSSProperties = {
  color: "var(--text-primary)",
  fontFamily: "var(--font-jetbrains), ui-monospace, monospace",
  whiteSpace: "pre",
};
const color = (value: string, ...tokens: string[]) =>
  Object.fromEntries(tokens.map((token) => [token, { color: value }]));

const theme: Record<string, CSSProperties> = {
  'code[class*="language-"]': base,
  'pre[class*="language-"]': base,
  ...color("var(--text-muted)", "comment", "prolog", "doctype", "cdata"),
  ...color("var(--text-secondary)", "punctuation", "operator"),
  ...color("var(--info)", "keyword", "tag", "boolean", "atrule"),
  ...color("var(--success)", "string", "char", "attr-value", "regex", "inserted"),
  ...color("var(--warning)", "number", "constant", "symbol", "attr-name"),
  ...color("var(--danger)", "deleted", "important"),
  function: { fontWeight: 600 },
  "class-name": { fontWeight: 600 },
};

function Pre({ children }: { children?: ReactNode }) {
  return (
    <pre className="code-block" tabIndex={0}>
      {children}
    </pre>
  );
}

export default function CodeBlock({ language, code }: { language: string; code: string }) {
  return (
    <SyntaxHighlighter language={language} style={theme} PreTag={Pre}>
      {code}
    </SyntaxHighlighter>
  );
}
