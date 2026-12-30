import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { fakeBrowser } from 'wxt/testing/fake-browser';
import { chatApi } from '@/features/chat/api';
import { slicesOf, ticksFor } from '@/features/chat/chart';
import { AnswerText } from '@/features/chat/components/AnswerText';
import { samePage } from '@/features/page/page-access';
import { readEvents } from '@/lib/sse';
import { getAccessToken, hasTokens, SignedOut } from '@/lib/tokens';

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
const pair = (n: number) => ({ access_token: `a${n}`, refresh_token: `r${n}`, expires_in: 900 });

beforeEach(async () => {
  let queue = Promise.resolve<unknown>(undefined);
  vi.stubGlobal('navigator', {
    ...navigator,
    locks: { request: (_: string, work: () => Promise<unknown>) => (queue = queue.then(work)) },
  });
  vi.stubGlobal('chrome', fakeBrowser);
  await chrome.storage.local.clear();
  await chrome.storage.local.set({ tokens: { access: 'a0', accessExpiresAt: 0, refresh: 'r0' } });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test('panels that need a token at the same time refresh only once', async () => {
  const fetch = vi.fn(async () => json(pair(1)));
  vi.stubGlobal('fetch', fetch);
  expect(await Promise.all([getAccessToken(), getAccessToken()])).toEqual(['a1', 'a1']);
  expect(fetch).toHaveBeenCalledTimes(1);
});

test('a refused access token is replaced and the request sent again', async () => {
  const seen: string[] = [];
  vi.stubGlobal('fetch', async (url: string, init: RequestInit) => {
    if (url.endsWith('/auth/refresh')) return json(pair(seen.length + 1));
    const token = new Headers(init.headers).get('Authorization')!;
    seen.push(token);
    return token === 'Bearer a1' ? json({ detail: 'no' }, 401) : json([]);
  });
  expect(await chatApi.list('')).toEqual([]);
  expect(seen).toEqual(['Bearer a1', 'Bearer a2']);
});

test('a refused refresh token signs the user out', async () => {
  vi.stubGlobal('fetch', async () => json({ detail: 'no' }, 401));
  await expect(getAccessToken()).rejects.toBeInstanceOf(SignedOut);
  expect(await hasTokens()).toBe(false);
});

test('events are read even when they arrive in odd pieces', async () => {
  const bytes = new TextEncoder().encode(': ping\n\ndata: {"t":"नमस्ते"}\n\ndata: {"t":"b"}\n\n');
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const byte of bytes) controller.enqueue(new Uint8Array([byte]));
      controller.close();
    },
  });
  const events = [];
  for await (const event of readEvents<{ t: string }>(body)) events.push(event.t);
  expect(events).toEqual(['नमस्ते', 'b']);
});

test('answers show no images, live links or raw HTML, and only known quotes are buttons', () => {
  const content =
    'Fact [1](#cite-1) fake [7](#cite-7) ![x](https://evil.example/?d=1) ' +
    '[click](https://evil.example) <img src="https://evil.example/2"> [js](javascript:alert(1))';
  const { container } = render(
    <AnswerText
      content={content}
      citations={[{ number: 1, quote: 'q' }]}
      openCitation={null}
      onCitation={() => undefined}
    />,
  );
  expect(screen.getAllByRole('button').map((button) => button.textContent)).toEqual(['1']);
  expect(container.querySelectorAll('img, a, script')).toHaveLength(0);
});

test('addresses that differ only after # are the same page', () => {
  expect(samePage('https://a.b/c#x', 'https://a.b/c')).toBe(true);
  expect(samePage('https://a.b/c?x', 'https://a.b/c')).toBe(false);
});

const chart = (values: (number | null)[], type = 'bar') =>
  JSON.stringify({
    type,
    title: 'Revenue by month',
    unit: '₹',
    labels: ['Dec-2025', 'Jan-2026', '<b>Feb</b>'],
    series: [{ name: 'Revenue', values }],
  });

function showAnswer(content: string) {
  return render(
    <AnswerText content={content} citations={[]} openCitation={null} onCitation={() => {}} />,
  ).container;
}

test.each(['bar', 'line'])('a %s chart is drawn with a table of its exact numbers', (type) => {
  const answer = showAnswer(
    `Here:\n\n\`\`\`chart\n${chart([26357397.15, null, -4], type)}\n\`\`\`\n\nDone.`,
  );
  expect(screen.getByText('Revenue by month')).toBeTruthy();
  const cells = [...answer.querySelectorAll('tbody td')].map((cell) => cell.textContent);
  expect(cells).toEqual(['26,357,397.15', '–', '-4']);
  expect(answer.querySelector('b')).toBeNull();
  expect(answer.querySelector('pre')).toBeNull();
});

test('a broken chart is not shown, and other code still is', () => {
  const answer = showAnswer('```chart\n{"type": "bar"\n```\n\n```js\nlet a;\n```');
  expect(answer.textContent?.trim()).toBe('let a;');
});

test('the lines behind a chart are round and enclose the values', () => {
  expect(ticksFor([1200, 1950, 1700])).toEqual([1000, 1500, 2000]);
  expect(ticksFor([3, 47])).toEqual([0, 20, 40, 60]);
  expect(ticksFor([-0.3, 0.2])).toEqual([-0.4, -0.2, 0, 0.2]);
  expect(ticksFor([5, 5])).toEqual([4, 6]);
  expect(ticksFor([0, 0])[0]).toBe(0);
});

test('a pie shows each part of the whole, and joins the smallest when there are many', () => {
  const pie = (values: (number | null)[]) => ({
    type: 'pie' as const,
    title: 'T',
    unit: '',
    labels: values.map((_, index) => `Part ${index}`),
    series: [{ name: 'S', values }],
  });
  expect(slicesOf(pie([1, null, 3, 0]))).toEqual([
    { label: 'Part 2', value: 3, share: 0.75 },
    { label: 'Part 0', value: 1, share: 0.25 },
  ]);
  const many = slicesOf(pie(Array.from({ length: 12 }, () => 1)));
  expect(many).toHaveLength(8);
  expect(many[7]).toMatchObject({ label: 'Other (5)', value: 5 });
  showAnswer(`\`\`\`chart\n${JSON.stringify(pie([1, 3]))}\n\`\`\``);
  expect(screen.getByText('75%')).toBeTruthy();
});
