import React, { useState, type ReactNode } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeSanitize, { defaultSchema } from 'rehype-sanitize';
import { load as yamlLoad } from 'js-yaml';
import {
  Copy,
  Check,
  Info,
  AlertTriangle,
  AlertCircle,
  Lightbulb,
  ShieldAlert,
  ExternalLink,
} from 'lucide-react';
import { AuthenticatedMediaImage } from './AuthenticatedMediaImage';

interface MarkdownRendererProps {
  content: string;
  className?: string;
  modelId?: string;
}

function parseFrontmatter(markdown: string): { frontmatter: Record<string, any> | null; body: string } {
  if (!markdown) {
    return { frontmatter: null, body: '' };
  }

  const match = markdown.trim().match(/^---\r?\n([\s\S]*?)\r?\n---\s*(?:\r?\n|$)([\s\S]*)$/);
  if (!match) {
    return { frontmatter: null, body: markdown };
  }

  const yamlBlock = match[1].trim();
  const body = match[2].trim();

  try {
    const parsed = yamlLoad(yamlBlock);
    if (parsed && typeof parsed === 'object') {
      return { frontmatter: parsed as Record<string, any>, body };
    }
  } catch (e) {
    console.warn('Failed to parse YAML frontmatter:', e);
  }

  return { frontmatter: null, body: markdown };
}

function extractText(node: ReactNode): string {
  if (typeof node === 'string') return node;
  if (Array.isArray(node)) return node.map(extractText).join('');
  if (React.isValidElement(node)) {
    const props = (node as React.ReactElement<any>).props;
    if (props && props.children) {
      return extractText(props.children);
    }
  }
  return '';
}

function cleanAlertChildren(children: ReactNode): ReactNode {
  if (!children) return children;
  if (Array.isArray(children)) {
    let cleaned = false;
    return children.map((c) => {
      if (cleaned) return c;
      if (typeof c === 'string' && c.trim().length > 0) {
        cleaned = true;
        return c.replace(/^\[!(NOTE|TIP|WARNING|IMPORTANT|CAUTION)\]\s*/i, '');
      }
      if (React.isValidElement(c)) {
        cleaned = true;
        const el = c as React.ReactElement<any>;
        return React.cloneElement(el, {
          children: cleanAlertChildren(el.props.children),
        });
      }
      return c;
    });
  }
  if (typeof children === 'string') {
    return children.replace(/^\[!(NOTE|TIP|WARNING|IMPORTANT|CAUTION)\]\s*/i, '');
  }
  if (React.isValidElement(children)) {
    const el = children as React.ReactElement<any>;
    return React.cloneElement(el, {
      children: cleanAlertChildren(el.props.children),
    });
  }
  return children;
}

function CodeBlock({ language, code }: { language: string; code: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="hf-codeblock-wrapper">
      <div className="hf-codeblock-header">
        <span className="hf-codeblock-lang">{language || 'text'}</span>
        <button
          className="hf-codeblock-copy-btn"
          onClick={handleCopy}
          type="button"
          title="Copy code"
        >
          {copied ? <Check size={14} className="text-emerald" /> : <Copy size={14} />}
          <span>{copied ? 'Copied!' : 'Copy'}</span>
        </button>
      </div>
      <pre className="hf-codeblock-pre">
        <code>{code}</code>
      </pre>
    </div>
  );
}

const calloutIcons = {
  note: <Info size={18} className="hf-alert-icon hf-icon-blue" />,
  tip: <Lightbulb size={18} className="hf-alert-icon hf-icon-emerald" />,
  warning: <AlertTriangle size={18} className="hf-alert-icon hf-icon-amber" />,
  important: <AlertCircle size={18} className="hf-alert-icon hf-icon-purple" />,
  caution: <ShieldAlert size={18} className="hf-alert-icon hf-icon-rose" />,
};

const sanitizeSchema = {
  ...defaultSchema,
  protocols: {
    ...defaultSchema.protocols,
    src: defaultSchema.protocols?.src || ['http', 'https'],
  },
};

export function MarkdownRenderer({ content, className = '', modelId }: MarkdownRendererProps) {
  const { frontmatter, body } = parseFrontmatter(content);

  return (
    <div className={`hf-markdown-root ${className}`}>
      {/* Frontmatter Badges (HuggingFace Style) */}
      {frontmatter && Object.keys(frontmatter).length > 0 && (
        <div className="hf-frontmatter-bar">
          {Object.entries(frontmatter).map(([k, v]) => (
            <div key={k} className="hf-fm-chip">
              <span className="hf-fm-key">{k}:</span>
              <span className="hf-fm-val">
                {Array.isArray(v) ? v.join(', ') : typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v)}
              </span>
            </div>
          ))}
        </div>
      )}

      {/* Render Markdown Content Blocks */}
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[[rehypeSanitize, sanitizeSchema]]}
        components={{
          // Code block and inline code
          pre({ children }) {
            return <>{children}</>;
          },
          code({ className, children, ...props }) {
            const match = /language-(\w+)/.exec(className || '');
            const codeString = String(children).replace(/\n$/, '');
            const isMultiLine = codeString.includes('\n');
            if (match || isMultiLine) {
              return <CodeBlock language={match ? match[1] : ''} code={codeString} />;
            }
            return <code className="hf-inline-code" {...props}>{children}</code>;
          },

          // Callout & Blockquote
          blockquote({ children }) {
            const text = extractText(children).trim();
            const alertMatch = text.match(/^\[!(NOTE|TIP|WARNING|IMPORTANT|CAUTION)\]/i);
            if (alertMatch) {
              const type = alertMatch[1].toLowerCase() as keyof typeof calloutIcons;
              return (
                <div className={`hf-callout hf-callout-${type}`}>
                  <div className="hf-callout-header">
                    {calloutIcons[type] || calloutIcons.note}
                    <strong className="hf-callout-title">{type.toUpperCase()}</strong>
                  </div>
                  <div className="hf-callout-body">{cleanAlertChildren(children)}</div>
                </div>
              );
            }
            return <blockquote className="hf-blockquote">{children}</blockquote>;
          },

          // Headings
          h1({ children, ...props }) {
            return <h1 className="hf-heading hf-h1" {...props}>{children}</h1>;
          },
          h2({ children, ...props }) {
            return <h2 className="hf-heading hf-h2" {...props}>{children}</h2>;
          },
          h3({ children, ...props }) {
            return <h3 className="hf-heading hf-h3" {...props}>{children}</h3>;
          },
          h4({ children, ...props }) {
            return <h4 className="hf-heading hf-h4" {...props}>{children}</h4>;
          },
          h5({ children, ...props }) {
            return <h5 className="hf-heading hf-h5" {...props}>{children}</h5>;
          },
          h6({ children, ...props }) {
            return <h6 className="hf-heading hf-h6" {...props}>{children}</h6>;
          },

          // Tables
          table({ children, ...props }) {
            return (
              <div className="hf-table-wrapper">
                <table className="hf-table" {...props}>
                  {children}
                </table>
              </div>
            );
          },

          // Lists & Paragraphs
          ul({ children, ...props }) {
            return <ul className="hf-list" {...props}>{children}</ul>;
          },
          ol({ children, ...props }) {
            return <ol className="hf-ordered-list" {...props}>{children}</ol>;
          },
          p({ children, ...props }) {
            return <p className="hf-paragraph" {...props}>{children}</p>;
          },
          hr({ ...props }) {
            return <hr className="hf-divider" {...props} />;
          },

          // Links (blocked javascript:, data:, safe external open)
          a({ href, children, ...props }) {
            if (!href) return <span>{children}</span>;
            const cleanHref = href.trim().toLowerCase();
            if (
              cleanHref.startsWith('javascript:') ||
              cleanHref.startsWith('data:') ||
              cleanHref.startsWith('vbscript:') ||
              cleanHref.startsWith('file:')
            ) {
              return <span className="hf-blocked-link">{children}</span>;
            }
            const isExternal = cleanHref.startsWith('http://') || cleanHref.startsWith('https://');
            return (
              <a
                href={href}
                target={isExternal ? '_blank' : undefined}
                rel={isExternal ? 'noopener noreferrer nofollow' : undefined}
                className="hf-link"
                {...props}
              >
                <span>{children}</span>
                {isExternal && (
                  <ExternalLink size={12} style={{ display: 'inline', marginLeft: '3px' }} />
                )}
              </a>
            );
          },

          // Images (strictly enforce sovereign Air-Gap safety: block data:, file:, javascript:, and external URLs)
          img({ src, alt, ...props }) {
            if (!src) return null;
            const cleanSrc = src.trim().toLowerCase();
            if (
              cleanSrc.startsWith('javascript:') ||
              cleanSrc.startsWith('vbscript:') ||
              cleanSrc.startsWith('file:')
            ) {
              return null;
            }
            if (cleanSrc.startsWith('data:')) {
              return (
                <div
                  className="hf-local-path-alert"
                  style={{
                    margin: '0.75rem 0',
                    padding: '0.65rem 1rem',
                    borderRadius: '8px',
                    background: 'rgba(239, 68, 68, 0.12)',
                    border: '1px solid rgba(239, 68, 68, 0.35)',
                    color: '#f87171',
                    fontSize: '0.82rem',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.6rem',
                  }}
                >
                  <AlertTriangle size={18} style={{ flexShrink: 0 }} />
                  <div>
                    <strong>Base64 image strings are prohibited.</strong> Please upload the image through the model gallery or editor toolbar.
                  </div>
                </div>
              );
            }

            // Check if user entered a local operating system file path
            const isLocalOsPath =
              src.startsWith('/home/') ||
              src.startsWith('/root/') ||
              src.startsWith('/tmp/') ||
              src.startsWith('/var/') ||
              src.startsWith('/etc/') ||
              src.startsWith('/usr/') ||
              src.startsWith('file://') ||
              /^[a-zA-Z]:[\\/]/.test(src);

            if (isLocalOsPath) {
              return (
                <div
                  className="hf-local-path-alert"
                  style={{
                    margin: '0.75rem 0',
                    padding: '0.65rem 1rem',
                    borderRadius: '8px',
                    background: 'rgba(245, 158, 11, 0.12)',
                    border: '1px solid rgba(245, 158, 11, 0.35)',
                    color: '#fbbf24',
                    fontSize: '0.82rem',
                    display: 'flex',
                    alignItems: 'flex-start',
                    gap: '0.6rem',
                  }}
                >
                  <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
                  <div>
                    <div style={{ fontWeight: 600 }}>Local OS file paths are not accessible by the browser</div>
                    <div style={{ marginTop: '3px', opacity: 0.9, lineHeight: 1.5 }}>
                      Browsers block access to local file paths (such as <code>{src}</code>) for security reasons. Please upload the image file instead.
                    </div>
                  </div>
                </div>
              );
            }

            // Canonical or legacy platform API image route -> render with authenticated media loader
            if (src.startsWith('/api/v1/models/')) {
              return (
                <figure className="hf-figure my-3">
                  <AuthenticatedMediaImage
                    src={src}
                    alt={alt || ''}
                    modelId={modelId}
                    className="hf-img rounded border border-slate-700/60 max-h-96 object-contain"
                  />
                  {alt && <figcaption className="hf-figcaption text-xs text-slate-400 mt-1">{alt}</figcaption>}
                </figure>
              );
            }

            // Reject external http/https/s3/blob/ftp URLs for sovereign Air-Gap compliance
            if (/^(?:https?:|blob:|s3:|ftp:|\/\/)/i.test(src)) {
              return (
                <div
                  className="hf-local-path-alert"
                  style={{
                    margin: '0.75rem 0',
                    padding: '0.65rem 1rem',
                    borderRadius: '8px',
                    background: 'rgba(245, 158, 11, 0.12)',
                    border: '1px solid rgba(245, 158, 11, 0.35)',
                    color: '#fbbf24',
                    fontSize: '0.82rem',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.6rem',
                  }}
                >
                  <AlertTriangle size={18} style={{ flexShrink: 0 }} />
                  <div>
                    <strong>External images are not allowed in an Air-Gapped environment:</strong>{' '}
                    <code>{src}</code>. In an isolated enterprise environment, images must be uploaded exclusively to the model gallery.
                  </div>
                </div>
              );
            }

            // Internal relative paths
            if (src.startsWith('/')) {
              return (
                <figure className="hf-figure">
                  <img
                    src={src}
                    alt={alt || ''}
                    className="hf-img"
                    loading="lazy"
                    referrerPolicy="no-referrer"
                    {...props}
                  />
                  {alt && <figcaption className="hf-figcaption">{alt}</figcaption>}
                </figure>
              );
            }

            // Arbitrary/unverified paths reject
            return (
              <div
                className="hf-local-path-alert"
                style={{
                  margin: '0.75rem 0',
                  padding: '0.65rem 1rem',
                  borderRadius: '8px',
                  background: 'rgba(239, 68, 68, 0.12)',
                  border: '1px solid rgba(239, 68, 68, 0.35)',
                  color: '#f87171',
                  fontSize: '0.82rem',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.6rem',
                }}
              >
                <AlertTriangle size={18} style={{ flexShrink: 0 }} />
                <div>
                  <strong>Invalid image path:</strong> <code>{src}</code>.
                </div>
              </div>
            );
          },
        }}
      >
        {body}
      </ReactMarkdown>
    </div>
  );
}
