import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { MarkdownPreview } from './preview';

describe('MarkdownPreview server renderer', () => {
  it('renders headings, formatted text, lists, code, and equations to static HTML', () => {
    const lexicalJson = JSON.stringify({
      root: {
        type: 'root',
        children: [
          {
            type: 'heading',
            tag: 'h2',
            children: [{ type: 'text', text: 'Newton Laws', format: 0 }],
          },
          {
            type: 'paragraph',
            children: [
              { type: 'text', text: 'Force ', format: 1 },
              { type: 'equation', equation: 'F = ma', inline: true },
            ],
          },
          {
            type: 'list',
            listType: 'bullet',
            children: [
              {
                type: 'listitem',
                children: [{ type: 'text', text: 'Inertia', format: 0 }],
              },
            ],
          },
          {
            type: 'code',
            language: 'ts',
            children: [{ type: 'text', text: 'const g = 9.81;' }],
          },
        ],
      },
    });

    const html = renderToStaticMarkup(<MarkdownPreview content={lexicalJson} />);

    expect(html).toContain('<h2');
    expect(html).toContain('Newton Laws');
    expect(html).toContain('<strong');
    expect(html).toContain('katex');
    expect(html).toContain('<ul');
    expect(html).toContain('Inertia');
    expect(html).toContain('const g = 9.81;');
  });

  it('strips unsafe javascript URLs from links', () => {
    const lexicalJson = JSON.stringify({
      root: {
        type: 'root',
        children: [
          {
            type: 'paragraph',
            children: [
              {
                type: 'link',
                url: 'javascript:alert(1)',
                children: [{ type: 'text', text: 'Click', format: 0 }],
              },
            ],
          },
        ],
      },
    });

    const html = renderToStaticMarkup(<MarkdownPreview content={lexicalJson} />);

    expect(html).not.toContain('href=');
    expect(html).toContain('Click');
  });

  it('returns empty markup for invalid JSON or empty content', () => {
    expect(renderToStaticMarkup(<MarkdownPreview content={null} />)).toBe('');
    expect(renderToStaticMarkup(<MarkdownPreview content="{not json" />)).toBe(
      ''
    );
  });
});
