import { API_URL } from '@/lib/config';
import { post, saveTokens, type TokenResponse } from '@/lib/tokens';

function base64Url(bytes: Uint8Array): string {
  return btoa(String.fromCharCode(...bytes))
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=+$/, '');
}

const SIGN_IN_ERRORS: Record<string, string> = {
  google_not_configured: "Google sign-in isn't set up on the server yet. See the README.",
  sign_in_refused: 'Google sign-in was cancelled.',
  email_not_verified: 'Google has not verified this email address.',
};

export async function signIn(): Promise<void> {
  const verifier = base64Url(crypto.getRandomValues(new Uint8Array(48)));
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
  const state = base64Url(crypto.getRandomValues(new Uint8Array(24)));
  const url = new URL(`${API_URL}/auth/google/start`);
  url.searchParams.set('code_challenge', base64Url(new Uint8Array(digest)));
  url.searchParams.set('state', state);

  let result: string | undefined;
  try {
    result = await chrome.identity.launchWebAuthFlow({ url: url.href, interactive: true });
  } catch (error) {
    if (/not approve|cancel|closed/i.test(String(error))) {
      throw new Error('Sign-in was closed before it finished.', { cause: error });
    }
    throw new Error("The sign-in page didn't load. Check that the LeoExAI server is running.", {
      cause: error,
    });
  }
  const params = new URL(result ?? 'https://invalid/').searchParams;
  if (params.get('state') !== state) throw new Error('Sign-in failed. Try again.');
  const problem = params.get('error');
  if (problem) throw new Error(SIGN_IN_ERRORS[problem] ?? 'Sign-in failed. Try again.');

  const response = await post('/auth/token', {
    code: params.get('code'),
    code_verifier: verifier,
  });
  if (!response.ok) throw new Error('Sign-in expired. Try again.');
  await saveTokens((await response.json()) as TokenResponse);
}
