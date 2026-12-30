import { sendJson } from '@/lib/http';
import { clearTokens } from '@/lib/tokens';
import type { User } from '@/types/api';

export const accountApi = {
  me: () => sendJson<User>('/me'),
  deleteAccount: () => sendJson<void>('/me', 'DELETE'),

  async signOut(): Promise<void> {
    await sendJson<void>('/auth/logout', 'POST').catch(() => undefined);
    await clearTokens();
  },
};
