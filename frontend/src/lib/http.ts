import { API_URL, SERVER_UNREACHABLE } from './config';
import { getAccessToken } from './tokens';

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const attempt = async (token: string) => {
    const headers = new Headers(init.headers);
    headers.set('Authorization', `Bearer ${token}`);
    if (init.body) headers.set('Content-Type', 'application/json');
    try {
      return await fetch(`${API_URL}${path}`, { ...init, headers });
    } catch (error) {
      if (init.signal?.aborted) throw error;
      throw new ApiError(0, SERVER_UNREACHABLE);
    }
  };
  const token = await getAccessToken();
  let response = await attempt(token);
  if (response.status === 401) response = await attempt(await getAccessToken(token));
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    const detail = typeof body?.detail === 'string' ? body.detail : null;
    throw new ApiError(response.status, detail ?? 'The LeoExAI server had a problem. Try again.');
  }
  return response;
}

export async function sendJson<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await send(path, {
    method,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return (response.status === 204 ? undefined : await response.json()) as T;
}
