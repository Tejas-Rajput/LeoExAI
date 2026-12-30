import { send, sendJson } from '@/lib/http';
import { readEvents } from '@/lib/sse';
import type { AnswerEvent, AskRequest, Chat, ChatDetail } from '@/types/api';

export const chatApi = {
  list: (query: string) => sendJson<Chat[]>(`/chats?q=${encodeURIComponent(query)}`),
  get: (id: string) => sendJson<ChatDetail>(`/chats/${id}`),
  create: (page_url: string, page_title: string) =>
    sendJson<ChatDetail>('/chats', 'POST', { page_url, page_title: page_title.slice(0, 500) }),
  rename: (id: string, title: string) => sendJson<Chat>(`/chats/${id}`, 'PATCH', { title }),
  delete: (id: string) => sendJson<void>(`/chats/${id}`, 'DELETE'),
  stop: (id: string) => sendJson<void>(`/chats/${id}/stop`, 'POST'),

  async *ask(id: string, body: AskRequest, signal: AbortSignal): AsyncGenerator<AnswerEvent> {
    const response = await send(`/chats/${id}/messages`, {
      method: 'POST',
      body: JSON.stringify(body),
      signal,
    });
    if (response.body) yield* readEvents<AnswerEvent>(response.body);
  },
};
