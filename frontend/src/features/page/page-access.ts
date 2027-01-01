import type { ExtractedPage, ExtractResult } from './extract-page';

export interface TabInfo {
  id: number;
  url: string;
  title: string;
}

export class PageError extends Error {}

export function isReadableUrl(url: string): boolean {
  return /^https?:\/\//.test(url);
}

export function samePage(a: string, b: string): boolean {
  return a.split('#')[0] === b.split('#')[0];
}

export function siteName(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
}

async function run<Args extends unknown[], Result>(
  tab: TabInfo,
  script: { files: string[] } | { func: (...args: Args) => Result; args: Args },
): Promise<unknown> {
  const inject = async () => {
    const results = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      ...(script as { files: string[] }),
    });
    return results[0]?.result;
  };
  try {
    return await inject();
  } catch {
    const { protocol, hostname } = new URL(tab.url);
    const allowed = await chrome.permissions.request({
      origins: [`${protocol}//${hostname}/*`],
    });
    if (!allowed) {
      throw new PageError(
        `LeoExAI needs your permission to read ${siteName(tab.url)}. Try again and choose Allow.`,
      );
    }
    try {
      return await inject();
    } catch {
      throw new PageError('Chrome does not let extensions read this page.');
    }
  }
}

/** Call it from a click, because Chrome may need to ask permission. */
export async function capturePage(tab: TabInfo): Promise<ExtractedPage> {
  if (!isReadableUrl(tab.url)) {
    throw new PageError("LeoExAI can't read Chrome's own pages. Open a website and try again.");
  }
  const result = (await run(tab, { files: ['/extract.js'] })) as ExtractResult | undefined;
  if (!result) throw new PageError('This page could not be read. Reload it and try again.');
  if ('error' in result) {
    throw new PageError("LeoExAI can't read PDFs, images or videos yet.");
  }
  if (!result.text) {
    throw new PageError('No text was found on this page. If it is still loading, try again.');
  }
  return result;
}

/** Runs inside the page, so it can't use anything defined outside it. */
function findInPage(quote: string): boolean {
  const find = (text: string) =>
    (window as unknown as { find: (...args: unknown[]) => boolean }).find(
      text,
      false,
      false,
      true,
      false,
      false,
      false,
    );
  window.getSelection()?.removeAllRanges();
  const words = quote.split(/\s+/);
  // The reader puts " | " between table cells, which the page itself does not show.
  const [cell] = quote.split(' | ').sort((a, b) => b.length - a.length);
  const attempts = [quote, words.slice(0, 6).join(' '), words.slice(-6).join(' '), cell];
  if (!attempts.some((text) => text && find(text))) return false;
  const node = window.getSelection()?.anchorNode;
  const element = node instanceof Element ? node : node?.parentElement;
  element?.scrollIntoView({ block: 'center' });
  return true;
}

export async function showQuote(tab: TabInfo, quote: string): Promise<boolean> {
  return Boolean(await run(tab, { func: findInPage, args: [quote] }));
}
