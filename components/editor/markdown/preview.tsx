import React from 'react';
import katex from 'katex';
import { editorTheme } from '@/components/editor/themes/editor-theme';
import { cn } from '@/lib/utils';

export interface MarkdownPreviewProps {
  content?: string | null;
  className?: string;
}

interface SerializedNode {
  type: string;
  children?: SerializedNode[];
  text?: string;
  format?: number | string;
  tag?: string;
  listType?: 'bullet' | 'number' | 'check';
  checked?: boolean;
  start?: number;
  url?: string;
  target?: string | null;
  rel?: string | null;
  language?: string;
  code?: string;
  src?: string;
  altText?: string;
  width?: number | 'inherit';
  height?: number | 'inherit';
  equation?: string;
  inline?: boolean;
  headerState?: number;
  colSpan?: number;
  rowSpan?: number;
}

const FORMAT_BOLD = 1;
const FORMAT_ITALIC = 2;
const FORMAT_STRIKETHROUGH = 4;
const FORMAT_UNDERLINE = 8;
const FORMAT_CODE = 16;
const FORMAT_SUBSCRIPT = 32;
const FORMAT_SUPERSCRIPT = 64;

const SAFE_URL_PROTOCOLS = new Set(['http:', 'https:', 'mailto:', 'tel:']);

function sanitizeUrl(url?: string): string | null {
  if (!url) return null;
  if (url.startsWith('/') || url.startsWith('#')) return url;
  try {
    const parsed = new URL(url);
    return SAFE_URL_PROTOCOLS.has(parsed.protocol) ? url : null;
  } catch {
    return null;
  }
}

function extractCodeText(node: SerializedNode): string {
  if (Array.isArray(node.children)) {
    return node.children
      .map((child) => {
        if (child.type === 'linebreak') return '\n';
        if (child.type === 'tab') return '\t';
        return child.text ?? '';
      })
      .join('');
  }
  return node.code ?? '';
}

function renderTextNode(node: SerializedNode, key: string): React.ReactNode {
  const text = node.text ?? '';
  const format = typeof node.format === 'number' ? node.format : 0;

  if (format === 0) {
    return <React.Fragment key={key}>{text}</React.Fragment>;
  }

  let element: React.ReactNode = text;
  if (format & FORMAT_CODE) {
    element = <code className={editorTheme.text?.code}>{element}</code>;
  }
  if (format & FORMAT_BOLD) {
    element = <strong className={editorTheme.text?.bold}>{element}</strong>;
  }
  if (format & FORMAT_ITALIC) {
    element = <em className={editorTheme.text?.italic}>{element}</em>;
  }
  if (format & FORMAT_UNDERLINE && format & FORMAT_STRIKETHROUGH) {
    element = (
      <span className={editorTheme.text?.underlineStrikethrough}>{element}</span>
    );
  } else {
    if (format & FORMAT_UNDERLINE) {
      element = <span className={editorTheme.text?.underline}>{element}</span>;
    }
    if (format & FORMAT_STRIKETHROUGH) {
      element = <s className={editorTheme.text?.strikethrough}>{element}</s>;
    }
  }
  if (format & FORMAT_SUBSCRIPT) {
    element = <sub className={editorTheme.text?.subscript}>{element}</sub>;
  }
  if (format & FORMAT_SUPERSCRIPT) {
    element = <sup className={editorTheme.text?.superscript}>{element}</sup>;
  }

  return <React.Fragment key={key}>{element}</React.Fragment>;
}

function renderChildren(
  children: SerializedNode[] | undefined,
  prefix: string,
  listDepth = 0
): React.ReactNode[] {
  if (!children?.length) return [];
  return children.map((child, index) =>
    renderNode(child, `${prefix}-${index}`, listDepth)
  );
}

function renderNode(
  node: SerializedNode,
  key: string,
  listDepth = 0
): React.ReactNode {
  switch (node.type) {
    case 'root':
      return (
        <React.Fragment key={key}>
          {renderChildren(node.children, key, listDepth)}
        </React.Fragment>
      );

    case 'text':
      return renderTextNode(node, key);

    case 'linebreak':
      return <br key={key} />;

    case 'tab':
      return <React.Fragment key={key}>{'\t'}</React.Fragment>;

    case 'paragraph': {
      const children = renderChildren(node.children, key, listDepth);
      return (
        <p key={key} className={editorTheme.paragraph}>
          {children.length > 0 ? children : <br />}
        </p>
      );
    }

    case 'heading': {
      const tag = node.tag ?? 'h2';
      const headingClasses = editorTheme.heading as
        | Record<string, string>
        | undefined;
      const className = headingClasses?.[tag] ?? headingClasses?.h2;
      const children = renderChildren(node.children, key, listDepth);
      if (tag === 'h1') return <h1 key={key} className={className}>{children}</h1>;
      if (tag === 'h2') return <h2 key={key} className={className}>{children}</h2>;
      if (tag === 'h3') return <h3 key={key} className={className}>{children}</h3>;
      if (tag === 'h4') return <h4 key={key} className={className}>{children}</h4>;
      if (tag === 'h5') return <h5 key={key} className={className}>{children}</h5>;
      return <h6 key={key} className={className}>{children}</h6>;
    }

    case 'quote':
      return (
        <blockquote key={key} className={editorTheme.quote}>
          {renderChildren(node.children, key, listDepth)}
        </blockquote>
      );

    case 'list': {
      const nextDepth = listDepth + 1;
      const children = renderChildren(node.children, key, nextDepth);
      if (node.listType === 'number') {
        const depthClasses = editorTheme.list?.olDepth;
        const depthClass =
          depthClasses?.[Math.min(listDepth, depthClasses.length - 1)];
        return (
          <ol
            key={key}
            start={node.start}
            className={cn(editorTheme.list?.ol, depthClass)}
          >
            {children}
          </ol>
        );
      }
      if (node.listType === 'check') {
        return (
          <ul key={key} className={editorTheme.list?.checklist}>
            {children}
          </ul>
        );
      }
      const depthClasses = editorTheme.list?.ulDepth;
      const depthClass =
        depthClasses?.[Math.min(listDepth, depthClasses.length - 1)];
      return (
        <ul key={key} className={cn(editorTheme.list?.ul, depthClass)}>
          {children}
        </ul>
      );
    }

    case 'listitem': {
      const hasNestedList = node.children?.some(
        (child) => child.type === 'list'
      );
      const isChecklist = typeof node.checked === 'boolean';
      const className = hasNestedList
        ? cn(editorTheme.list?.listitem, editorTheme.list?.nested?.listitem)
        : isChecklist
          ? node.checked
            ? editorTheme.list?.listitemChecked
            : editorTheme.list?.listitemUnchecked
          : editorTheme.list?.listitem;
      return (
        <li
          key={key}
          className={className}
          aria-checked={isChecklist ? node.checked : undefined}
        >
          {renderChildren(node.children, key, listDepth)}
        </li>
      );
    }

    case 'link':
    case 'autolink': {
      const href = sanitizeUrl(node.url);
      const children = renderChildren(node.children, key, listDepth);
      if (!href) {
        return <span key={key}>{children}</span>;
      }
      const isExternal = href.startsWith('http://') || href.startsWith('https://');
      return (
        <a
          key={key}
          href={href}
          target={node.target ?? (isExternal ? '_blank' : undefined)}
          rel={node.rel ?? (isExternal ? 'noopener noreferrer' : undefined)}
          className={editorTheme.link}
        >
          {children}
        </a>
      );
    }

    case 'code': {
      const language = node.language || 'text';
      const codeText = extractCodeText(node);
      return (
        <div
          key={key}
          className="my-4 overflow-hidden rounded-lg border bg-muted/40"
        >
          <div className="border-b bg-muted/60 px-3 py-1.5 text-xs font-medium text-muted-foreground">
            {language}
          </div>
          <pre className="overflow-x-auto p-4 font-mono text-sm leading-relaxed">
            <code>{codeText}</code>
          </pre>
        </div>
      );
    }

    case 'horizontalrule':
      return <hr key={key} className={editorTheme.hr} />;

    case 'image': {
      const src = sanitizeUrl(node.src);
      if (!src) return null;
      const width = typeof node.width === 'number' && node.width > 0 ? node.width : undefined;
      const height = typeof node.height === 'number' && node.height > 0 ? node.height : undefined;
      return (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          key={key}
          src={src}
          alt={node.altText ?? ''}
          width={width}
          height={height}
          loading="lazy"
          className="my-4 max-w-full rounded-md"
        />
      );
    }

    case 'equation': {
      const equation = node.equation ?? '';
      const inline = Boolean(node.inline);
      const html = katex.renderToString(equation, {
        displayMode: !inline,
        errorColor: '#cc0000',
        output: 'html',
        strict: 'warn',
        throwOnError: false,
        trust: false,
      });
      if (inline) {
        return (
          <span
            key={key}
            className="editor-equation"
            dangerouslySetInnerHTML={{ __html: html }}
          />
        );
      }
      return (
        <div
          key={key}
          className="editor-equation my-4 overflow-x-auto"
          dangerouslySetInnerHTML={{ __html: html }}
        />
      );
    }

    case 'table':
      return (
        <div key={key} className="my-4 overflow-x-auto">
          <table className={editorTheme.table}>
            <tbody>{renderChildren(node.children, key, listDepth)}</tbody>
          </table>
        </div>
      );

    case 'tablerow':
      return (
        <tr key={key} className={editorTheme.tableRowStriping}>
          {renderChildren(node.children, key, listDepth)}
        </tr>
      );

    case 'tablecell': {
      const isHeader = Boolean(node.headerState);
      const CellTag = isHeader ? 'th' : 'td';
      return (
        <CellTag
          key={key}
          colSpan={node.colSpan}
          rowSpan={node.rowSpan}
          className={
            isHeader ? editorTheme.tableCellHeader : editorTheme.tableCell
          }
        >
          {renderChildren(node.children, key, listDepth)}
        </CellTag>
      );
    }

    default:
      if (node.children?.length) {
        return (
          <React.Fragment key={key}>
            {renderChildren(node.children, key, listDepth)}
          </React.Fragment>
        );
      }
      return null;
  }
}

export function parseLexicalState(content?: string | null): SerializedNode | null {
  if (!content) return null;
  try {
    const parsed = JSON.parse(content) as { root?: SerializedNode };
    if (parsed?.root && parsed.root.type === 'root') {
      return parsed.root;
    }
    return null;
  } catch {
    return null;
  }
}

export const MarkdownPreview = ({
  content,
  className = '',
}: MarkdownPreviewProps) => {
  const root = parseLexicalState(content);
  if (!root) {
    return null;
  }

  return (
    <div className={cn('lexical-preview relative', className)}>
      <div className="ContentEditable__root">{renderNode(root, 'root')}</div>
    </div>
  );
};
