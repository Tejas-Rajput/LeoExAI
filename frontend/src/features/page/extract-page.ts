import { isProbablyReaderable, Readability } from '@mozilla/readability';

export const MAX_CHARS = 1_000_000;
const MIN_ARTICLE_CHARS = 1000;
const MIN_ARTICLE_SHARE = 0.5;

export interface ExtractedPage {
  url: string;
  title: string;
  text: string;
  mayLoadMore: boolean;
  truncated: boolean;
}

export type ExtractResult = ExtractedPage | { error: 'not_html' };

const SKIP = new Set([
  'SCRIPT',
  'STYLE',
  'NOSCRIPT',
  'TEMPLATE',
  'CANVAS',
  'IFRAME',
  'OBJECT',
  'EMBED',
  'VIDEO',
  'AUDIO',
  'HEAD',
  // Form fields can hold passwords and card numbers.
  'INPUT',
  'TEXTAREA',
  'SELECT',
]);
const INLINE = new Set([
  'A',
  'ABBR',
  'B',
  'BDI',
  'BDO',
  'CITE',
  'CODE',
  'DEL',
  'DFN',
  'EM',
  'FONT',
  'I',
  'INS',
  'KBD',
  'LABEL',
  'MARK',
  'Q',
  'S',
  'SAMP',
  'SLOT',
  'SMALL',
  'SPAN',
  'STRONG',
  'SUB',
  'SUP',
  'TIME',
  'U',
  'VAR',
  'WBR',
]);

/** Text the user can't see is left out. It is noise, and a way to hide instructions for the AI. */
function isVisible(element: Element, checkOpacity = true): boolean {
  const style = element.ownerDocument.defaultView?.getComputedStyle(element);
  // Such an element has no box of its own, so it never counts as visible, but its content can be.
  if (style?.display === 'contents') return true;
  if (typeof element.checkVisibility === 'function') {
    return element.checkVisibility({ opacityProperty: checkOpacity, visibilityProperty: true });
  }
  return !style || (style.display !== 'none' && style.visibility !== 'hidden');
}

type VisibleCheck = (element: Element, checkOpacity?: boolean) => boolean;

function readChart(svg: Element, visible: VisibleCheck): string {
  // Chart libraries label points for screen readers, often on see-through shapes.
  const shown = (selector: string) =>
    [...svg.querySelectorAll(selector)].filter((element) => visible(element, false));
  const labels = shown('[aria-label]').map((element) => element.getAttribute('aria-label'));
  const words = labels.length ? labels : shown('text').map((element) => element.textContent);
  const lines = words.map((word) => word?.replace(/\s+/g, ' ').trim()).filter(Boolean);
  return [...new Set(lines)].join('\n');
}

function readText(root: Node, visible: VisibleCheck): string {
  let out = '';
  const breakLine = () => {
    if (out && !out.endsWith('\n')) out += '\n';
  };

  const visit = (node: Node, preformatted: boolean): void => {
    if (node.nodeType === Node.TEXT_NODE) {
      const raw = node.textContent ?? '';
      if (preformatted) {
        out += raw;
        return;
      }
      let text = raw.replace(/\s+/g, ' ');
      if (!out || /\s$/.test(out)) text = text.trimStart();
      out += text;
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE) {
      node.childNodes.forEach((child) => visit(child, preformatted));
      return;
    }
    const element = node as Element;
    const tag = element.tagName.toUpperCase();
    if (SKIP.has(tag)) return;
    if (tag === 'BR') {
      out += '\n';
      return;
    }
    if (!visible(element)) return;

    if (tag === 'SVG') {
      const chart = readChart(element, visible);
      if (chart) {
        breakLine();
        out += `${chart}\n`;
      }
      return;
    }

    const block = !INLINE.has(tag);
    const cell = tag === 'TD' || tag === 'TH';
    if (cell) {
      if (out && !/\s$/.test(out)) out += ' | ';
    } else if (block) {
      breakLine();
    }
    if (tag === 'LI') out += '- ';

    let children: Iterable<Node> = element.childNodes;
    if (element.shadowRoot) children = element.shadowRoot.childNodes;
    else if (tag === 'SLOT') {
      const assigned = (element as HTMLSlotElement).assignedNodes({ flatten: true });
      if (assigned.length > 0) children = assigned;
    }
    for (const child of [...children]) visit(child, preformatted || tag === 'PRE');
    if (block && !cell) breakLine();
  };

  visit(root, false);
  return out
    .replace(/[ \t]+\n/g, '\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

function readArticle(doc: Document): string {
  const clone = doc.cloneNode(true) as Document;
  const originals = doc.querySelectorAll('*');
  const copies = clone.querySelectorAll('*');
  originals.forEach((element, i) => {
    if (element !== doc.documentElement && element !== doc.body && !isVisible(element)) {
      copies[i]?.remove();
    }
  });
  const article = new Readability(clone).parse();
  if (!article?.content) return '';
  const parsed = new DOMParser().parseFromString(article.content, 'text/html');
  return readText(parsed.body, () => true);
}

export function extractPage(doc: Document): ExtractResult {
  if (!/^(text\/html|application\/xhtml\+xml|text\/plain)$/.test(doc.contentType)) {
    return { error: 'not_html' };
  }
  const everything = doc.body ? readText(doc.body, isVisible) : '';
  let text = everything;
  let mayLoadMore = true;
  try {
    if (isProbablyReaderable(doc)) {
      const article = readArticle(doc);
      if (
        article.length >= MIN_ARTICLE_CHARS &&
        article.length >= everything.length * MIN_ARTICLE_SHARE
      ) {
        text = article;
        mayLoadMore = false;
      }
    }
  } catch {
    // Readability can fail on unusual pages. The visible text is still good.
  }
  return {
    url: doc.location.href,
    title: doc.title.trim() || doc.location.hostname,
    text: text.slice(0, MAX_CHARS),
    mayLoadMore,
    truncated: text.length > MAX_CHARS,
  };
}
