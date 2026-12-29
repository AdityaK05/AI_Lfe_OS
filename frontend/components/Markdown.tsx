"use client";

import { createContext, isValidElement, lazy, memo, Suspense, useContext, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

const CodeBlock = lazy(() => import("./CodeBlock"));

const InsideLink = createContext(false);

function ExternalLink({ href, children }: { href?: string; children: ReactNode }) {
  if (!href) return <span>{children}</span>;
  if (href.startsWith("#")) return <a href={href}>{children}</a>;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer">
      <InsideLink.Provider value={true}>{children}</InsideLink.Provider>
    </a>
  );
}

// Remote images are never fetched: the URL itself can leak data.
function ImageLink({ src, alt }: { src?: string; alt?: string }) {
  const nested = useContext(InsideLink);
  const label = `Image: ${alt || src || "untitled"}`;
  if (nested || !src) return <span>{label}</span>;
  return <ExternalLink href={src}>{label}</ExternalLink>;
}

const components: Components = {
  a: ({ href, children }) => <ExternalLink href={href}>{children}</ExternalLink>,
  img: ({ src, alt }) => <ImageLink src={typeof src === "string" ? src : undefined} alt={alt} />,
  h1: ({ children }) => <h3>{children}</h3>,
  h2: ({ children }) => <h3>{children}</h3>,
  h3: ({ children }) => <h4>{children}</h4>,
  table: ({ children }) => (
    <div className="max-w-full overflow-x-auto" tabIndex={0}>
      <table>{children}</table>
    </div>
  ),
  pre: ({ children }) => {
    const props = isValidElement<{ className?: string; children?: ReactNode }>(children) ? children.props : {};
    const code = String(props.children ?? "").replace(/\n$/, "");
    const language = /language-([\w-]+)/.exec(props.className ?? "")?.[1];
    const plain = (
      <pre className="code-block" tabIndex={0}>
        <code>{code}</code>
      </pre>
    );
    if (!language) return plain;
    return (
      <Suspense fallback={plain}>
        <CodeBlock language={language} code={code} />
      </Suspense>
    );
  },
};

function Markdown({ content }: { content: string }) {
  return (
    <div className="markdown min-w-0">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </ReactMarkdown>
    </div>
  );
}

export default memo(Markdown);
