import { API_URL, SERVER_UNREACHABLE } from './config';

interface Tokens {
  access: string;
  accessExpiresAt: number;
  refresh: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  expires_in: number;
}

export class SignedOut extends Error {}

const KEY = 'tokens';

async function readTokens(): Promise<Tokens | null> {
  const stored = await chrome.storage.local.get<{ tokens?: Tokens }>(KEY);
  return stored.tokens ?? null;
}

export async function saveTokens(reply: TokenResponse): Promise<string> {
  const tokens: Tokens = {
    access: reply.access_token,
    accessExpiresAt: Date.now() + (reply.expires_in - 30) * 1000,
    refresh: reply.refresh_token,
  };
  await chrome.storage.local.set({ [KEY]: tokens });
  return tokens.access;
}

export async function clearTokens(): Promise<void> {
  await chrome.storage.local.remove(KEY);
}

export async function hasTokens(): Promise<boolean> {
  return (await readTokens()) !== null;
}

export function onSignedOut(callback: () => void): () => void {
  const listener = (changes: Record<string, chrome.storage.StorageChange>, area: string) => {
    if (area === 'local' && changes[KEY] && !changes[KEY].newValue) callback();
  };
  chrome.storage.onChanged.addListener(listener);
  return () => chrome.storage.onChanged.removeListener(listener);
}

export function post(path: string, body: unknown): Promise<Response> {
  return fetch(`${API_URL}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }).catch(() => {
    throw new Error(SERVER_UNREACHABLE);
  });
}

/** A refresh token works once, so only one LeoExAI panel may use it at a time. */
export async function getAccessToken(rejected?: string): Promise<string> {
  const usable = (tokens: Tokens) =>
    tokens.accessExpiresAt > Date.now() && tokens.access !== rejected;
  const tokens = await readTokens();
  if (!tokens) throw new SignedOut();
  if (usable(tokens)) return tokens.access;

  return navigator.locks.request('leoex-refresh', async () => {
    const latest = await readTokens(); // another panel may have refreshed while this one waited
    if (!latest) throw new SignedOut();
    if (usable(latest)) return latest.access;
    const response = await post('/auth/refresh', { refresh_token: latest.refresh });
    if (response.status === 401) {
      await clearTokens();
      throw new SignedOut();
    }
    if (!response.ok) throw new Error('The LeoExAI server had a problem. Try again.');
    return saveTokens((await response.json()) as TokenResponse);
  });
}
