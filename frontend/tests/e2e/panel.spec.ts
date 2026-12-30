import path from 'node:path';
import { type BrowserContext, chromium, expect, type Page, test } from '@playwright/test';

const EXTENSION = path.resolve('.output/chrome-mv3');
const ID = 'lkdpecgjceoidengjekajppjleiffbee';
const FACT = 'The tower was opened to the public in May 1889 after two years of work.';
const VISITORS = 'Adults: 1,200 in 1889, 1,950 in 1890, 1,700 in 1891. Children: 310, then 845.';

let context: BrowserContext;
let web: Page;
let panel: Page;

function html(title: string, body: string) {
  return { contentType: 'text/html', body: `<!doctype html><title>${title}</title>${body}` };
}

/**
 * Click the LeoExAI icon, which lets the extension read the tab. Playwright can't control a side
 * panel, so the same panel page is also opened in a tab of its own, told to watch the web tab.
 */
async function openPanel(): Promise<Page> {
  const browser = await context.browser()!.newBrowserCDPSession();
  const { targetInfos } = await browser.send('Target.getTargets', { filter: [{ type: 'tab' }] });
  const tab = targetInfos.find((target) => target.url === web.url())!;
  // Newer than Playwright's list of commands, so its types don't know it.
  const send = browser.send.bind(browser) as (method: string, params: object) => Promise<unknown>;
  await send('Extensions.triggerAction', { id: ID, targetId: tab.targetId });

  const page = await context.newPage();
  await page.addInitScript(() => {
    if (!globalThis.chrome?.tabs) return;
    const query = chrome.tabs.query.bind(chrome.tabs) as (q: object) => Promise<chrome.tabs.Tab[]>;
    const watched = async () => (await query({})).filter((found) => found.index === 0);
    Object.assign(chrome.tabs, { query: watched });
  });
  await page.goto(`chrome-extension://${ID}/sidepanel.html`);
  return page;
}

test.beforeEach(async () => {
  context = await chromium.launchPersistentContext('', {
    executablePath: process.env.CHROMIUM_PATH,
    channel: process.env.CHROMIUM_PATH ? undefined : 'chromium',
    headless: !process.env.HEADED,
    args: [
      `--disable-extensions-except=${EXTENSION}`,
      `--load-extension=${EXTENSION}`,
      '--enable-unsafe-extension-debugging',
    ],
  });
  await context.route('http://pages.localhost/**', (route) => {
    const other = route.request().url().includes('other');
    return route.fulfill(
      other
        ? html('Other page', '<p>Something else entirely, about boats and rivers.</p>')
        : html(
            'The Tower',
            `<h1>The Tower</h1><p>${FACT}</p><p>${VISITORS}</p><p hidden>HIDDEN</p>`,
          ),
    );
  });
  if (!context.serviceWorkers().length) await context.waitForEvent('serviceworker');
  web = context.pages()[0]!;
  await web.goto('http://pages.localhost/tower');
  panel = await openPanel();
  await panel.getByRole('button', { name: 'Sign in with Google' }).click();
  await expect(panel.getByRole('button', { name: 'Summarize this page' })).toBeVisible();
});

test.afterEach(() => context.close());

test('summarize, open a quote, ask, and see tokens counted', async () => {
  await expect(panel.getByLabel('Page').getByText('The Tower')).toBeVisible();
  await panel.getByRole('button', { name: 'Summarize this page' }).click();
  await expect(panel.getByRole('button', { name: 'Stop' })).toBeVisible();
  await expect(panel.getByText('And one invented.')).toBeVisible();
  await expect(panel.getByText('1,050 tokens used')).toBeVisible();

  await panel.getByRole('button', { name: 'Quote 1' }).click();
  await panel.getByRole('button', { name: 'Show on page' }).click();
  await expect
    .poll(() => web.evaluate(() => getSelection()?.toString()))
    .toMatch(/tower was opened/);

  await panel.getByLabel('Question about this page').fill('When did it open?');
  await panel.keyboard.press('Enter');
  await expect(panel.getByText('2,100 tokens used')).toBeVisible();
  await expect(panel.getByLabel('Question about this page')).toHaveValue('');
});

test('stop keeps the partial answer, and retry replaces it', async () => {
  await panel.getByRole('button', { name: 'Summarize this page' }).click();
  await expect(panel.getByText('Here is')).toBeVisible();
  await panel.getByRole('button', { name: 'Stop' }).click();
  await expect(panel.getByText('You stopped this answer.')).toBeVisible();
  await panel.getByRole('button', { name: 'Retry' }).click();
  await expect(panel.getByText('And one invented.')).toBeVisible();
  await expect(panel.getByText('You stopped this answer.')).toBeHidden();
  await expect(panel.getByRole('log').getByRole('listitem')).toHaveCount(2);
});

test('chats can be reopened, renamed, searched and deleted', async () => {
  await panel.getByRole('button', { name: 'Summarize this page' }).click();
  await expect(panel.getByText('1,050 tokens used')).toBeVisible();

  await web.goto('http://pages.localhost/other');
  await expect(panel.getByText('This chat is about a different page')).toBeVisible();
  await panel.getByRole('button', { name: 'Ask about this page' }).click();
  await expect(panel.getByLabel('Page').getByText('Other page')).toBeVisible();

  await panel.getByRole('button', { name: 'Your chats' }).click();
  await panel.getByRole('button', { name: 'Rename The Tower' }).first().click();
  const name = `Tower notes ${Date.now()}`;
  await panel.getByLabel('Chat name').fill(name);
  await panel.keyboard.press('Enter');
  await panel.getByLabel('Search chats').fill(name);
  await expect(panel.getByRole('dialog').getByRole('listitem')).toHaveCount(1);
  await panel.getByRole('dialog').getByText(name).click();
  await expect(panel.getByRole('heading', { name })).toBeVisible();
  await expect(panel.getByText('1,050 tokens used')).toBeVisible();

  await panel.getByLabel('Question about this page').fill('And?');
  await panel.getByRole('button', { name: 'Send' }).click();
  await expect(panel.getByText('2,100 tokens used')).toBeVisible();

  await panel.getByRole('button', { name: 'Your chats' }).click();
  await panel.getByRole('button', { name: `Delete ${name}` }).click();
  await panel.getByRole('button', { name: 'Delete chat' }).click();
  await panel.getByLabel('Search chats').fill(name);
  await expect(panel.getByText('No chats match your search.')).toBeVisible();
});

test('a chart is drawn from the page and is still there when the chat is reopened', async () => {
  await panel.getByLabel('Question about this page').fill('Draw the visitors by year');
  await panel.keyboard.press('Enter');
  const charts = panel.getByRole('figure', { name: 'Visitors by year' });
  await expect(charts).toHaveCount(2);
  await panel.getByRole('img', { name: 'Line chart: Visitors by year' }).focus();
  await panel.keyboard.press('ArrowLeft');
  await expect(charts.last().locator('strong')).toHaveText(['1,950', '845']);

  await panel.getByLabel('Question about this page').fill('Now a pie');
  await panel.keyboard.press('Enter');
  await expect(panel.getByRole('img', { name: 'Pie chart: Visitors in 1889' })).toBeVisible();
  await expect(panel.getByText('79.5%', { exact: true })).toBeVisible();

  await panel.getByRole('button', { name: 'New chat' }).click();
  await expect(charts).toHaveCount(0);
  await panel.getByRole('button', { name: 'Your chats' }).click();
  await panel.getByRole('dialog').getByText('The Tower').first().click();
  await charts.first().getByText('Show the numbers').click();
  await expect(charts.first().getByRole('cell', { name: '1,950' })).toBeVisible();
});

test("Chrome's own pages are explained, and signing out returns to sign-in", async () => {
  await web.goto('chrome://version');
  await expect(panel.getByText('LeoExAI can’t read this tab')).toBeVisible();
  await panel.getByRole('button', { name: 'Your chats' }).click();
  await panel.getByRole('button', { name: 'Sign out' }).click();
  await expect(panel.getByRole('button', { name: 'Sign in with Google' })).toBeVisible();
});

test('the theme starts dark, can be switched, and is remembered', async () => {
  const background = () => panel.evaluate(() => getComputedStyle(document.body).backgroundColor);
  expect(await background()).toBe('rgb(20, 20, 20)');
  await panel.getByRole('button', { name: 'Your chats' }).click();
  await panel.getByRole('button', { name: 'Light theme' }).click();
  expect(await background()).toBe('rgb(255, 255, 255)');
  await panel.reload();
  await expect(panel.getByRole('button', { name: 'Summarize this page' })).toBeVisible();
  expect(await background()).toBe('rgb(255, 255, 255)');
});
