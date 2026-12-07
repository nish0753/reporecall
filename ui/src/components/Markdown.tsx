import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { useDocContext } from "../lib/context";
import { assetUrl, parseCodeRef, protectDunders, resolveRelative } from "../lib/vault";
import { CodePill } from "./CodePill";
import { Diagram } from "./Diagram";

/**
 * Vault Markdown: relative images become zoomable diagrams served from the vault, inline
 * `path:line` code becomes a CodePill (projects only), and links to other vault .md files
 * navigate in-app.
 */
export function Markdown({
  content,
  className = "",
  inline = false,
}: {
  content: string;
  className?: string;
  inline?: boolean; // render a single line (titles, questions) without block wrappers
}) {
  const ctx = useDocContext();
  const source = protectDunders(content);

  const components: Components = {
    img: ({ src, alt }) => {
      const rel = typeof src === "string" ? resolveRelative(ctx.path, src) : null;
      if (!rel) return <img src={typeof src === "string" ? src : undefined} alt={alt ?? ""} />;
      return (
        <Diagram
          src={assetUrl(ctx.space, ctx.folder, rel)}
          downloadHref={assetUrl(ctx.space, ctx.folder, rel, true)}
          alt={alt ?? ""}
        />
      );
    },
    code: ({ className: cls, children, ...rest }) => {
      const text = String(children ?? "");
      const isBlock = Boolean(cls) || text.includes("\n");
      if (!isBlock && ctx.space === "projects") {
        const ref = parseCodeRef(text);
        if (ref) return <CodePill refInfo={ref} />;
      }
      return (
        <code className={cls} {...rest}>
          {children}
        </code>
      );
    },
    a: ({ href, children }) => {
      const rel = href && href.endsWith(".md") ? resolveRelative(ctx.path, href) : null;
      if (rel) {
        return (
          <a
            href="#"
            onClick={(e) => {
              e.preventDefault();
              ctx.navigate({ space: ctx.space, folder: ctx.folder, path: rel });
            }}
          >
            {children}
          </a>
        );
      }
      return (
        <a href={href} target="_blank" rel="noreferrer">
          {children}
        </a>
      );
    },
  };

  if (inline) {
    components.p = ({ children }) => <>{children}</>;
    return (
      <span className={`prose-vault-inline ${className}`}>
        <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
          {source}
        </ReactMarkdown>
      </span>
    );
  }
  return (
    <div className={`prose-vault ${className}`}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {source}
      </ReactMarkdown>
    </div>
  );
}
