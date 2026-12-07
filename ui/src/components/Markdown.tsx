import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { useDocContext } from "../lib/context";
import { useAssetUrl } from "../hooks/useAssetUrl";
import { parseCodeRef, protectDunders, resolveRelative } from "../lib/vault";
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
    // Wide tables scroll inside this frame on small screens instead of widening the page.
    table: ({ children }) => (
      <div className="table-frame">
        <table>{children}</table>
      </div>
    ),
    img: ({ src, alt }) => {
      const rel = typeof src === "string" ? resolveRelative(ctx.path, src) : null;
      if (!rel) return <img src={typeof src === "string" ? src : undefined} alt={alt ?? ""} />;
      return <VaultImage rel={rel} alt={alt ?? ""} />;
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

/** A vault image (diagram): resolves its URLs through the data source, then renders. */
function VaultImage({ rel, alt }: { rel: string; alt: string }) {
  const ctx = useDocContext();
  const src = useAssetUrl(ctx.space, ctx.folder, rel);
  const downloadHref = useAssetUrl(ctx.space, ctx.folder, rel, true);
  if (!src) return <span className="my-4 block h-40 animate-pulse rounded-lg bg-subtle" aria-label={alt} />;
  return <Diagram src={src} downloadHref={downloadHref ?? src} alt={alt} />;
}
