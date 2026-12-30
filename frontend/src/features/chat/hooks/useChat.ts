import { useCallback, useEffect, useRef, useState } from 'react';
import {
  capturePage,
  PageError,
  samePage,
  showQuote,
  type TabInfo,
} from '@/features/page/page-access';
import { deletePage, loadPage, savePage, type Snapshot } from '@/features/page/page-store';
import { ApiError } from '@/lib/http';
import { SignedOut } from '@/lib/tokens';
import type { AskRequest, ChatDetail, Citation, Message } from '@/types/api';
import { chatApi } from '../api';

export interface Draft {
  content: string;
  citations: Citation[];
  progress: string;
}

const EMPTY_DRAFT: Draft = { content: '', citations: [], progress: '' };
const isAbort = (error: unknown) => error instanceof DOMException && error.name === 'AbortError';

export function useChat(tab: TabInfo | null) {
  const [chat, setChat] = useState<ChatDetail | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [pendingText, setPendingText] = useState<string | null>(null);
  const [problem, setProblem] = useState('');
  const running = useRef<{ abort: AbortController; chatId: string | null } | null>(null);

  const leave = useCallback(() => {
    // Closing the request makes the server stop the answer and save what it has.
    running.current?.abort.abort();
    running.current = null;
    setDraft(null);
    setPendingText(null);
    setProblem('');
  }, []);

  useEffect(() => leave, [leave]);

  const newChat = useCallback(() => {
    leave();
    setChat(null);
    setSnapshot(null);
  }, [leave]);

  const openChat = useCallback(
    async (id: string) => {
      leave();
      try {
        const [detail, page] = await Promise.all([chatApi.get(id), loadPage(id)]);
        setChat(detail);
        setSnapshot(page);
      } catch (error) {
        setProblem((error as Error).message);
      }
    },
    [leave],
  );

  /** Returns false when nothing was sent, so the question can go back into the box. */
  const ask = async (action: AskRequest['action'], text = ''): Promise<boolean> => {
    if (running.current) return false;
    const run = { abort: new AbortController(), chatId: chat?.id ?? null };
    running.current = run;
    const active = () => running.current === run;
    let accepted = false;
    let finished = false;
    setProblem('');
    setDraft(EMPTY_DRAFT);
    if (action === 'retry') {
      setChat((open) => open && { ...open, messages: withoutLastAnswer(open.messages) });
    } else {
      setPendingText(action === 'summarize' ? 'Summarize this page' : text);
    }

    try {
      let page = snapshot;
      let target = chat;
      if (!page) {
        if (!tab) throw new PageError('Open a web page first.');
        if (target && !samePage(tab.url, target.page_url)) {
          throw new PageError('Open this chat’s page in the tab, so LeoExAI can read it again.');
        }
        const captured = await capturePage(tab);
        if (!active()) return false;
        if (!target) {
          target = await chatApi.create(captured.url, captured.title);
          if (!active()) return false;
          run.chatId = target.id;
          setChat(target);
        }
        page = await savePage(target.id, captured);
        if (!active()) return false;
        setSnapshot(page);
      }
      if (!target) throw new PageError('Start a new chat and try again.');

      const body = {
        action,
        text,
        page: { url: target.page_url, title: page.title.slice(0, 500), text: page.text },
      };
      for await (const event of chatApi.ask(target.id, body, run.abort.signal)) {
        if (!active()) return true;
        switch (event.type) {
          case 'start':
            accepted = true;
            setPendingText(null);
            setChat((open) => open && { ...open, messages: upsert(open.messages, event.message) });
            break;
          case 'status':
            setDraft((now) => now && { ...now, progress: event.text });
            break;
          case 'delta':
            setDraft((now) => now && { ...now, progress: '', content: now.content + event.text });
            break;
          case 'citation':
            setDraft((now) => now && { ...now, citations: [...now.citations, event.citation] });
            break;
          case 'done':
            finished = true;
            setChat(
              (open) =>
                open && {
                  ...open,
                  messages: upsert(open.messages, event.message),
                  tokens_used: event.tokens_used,
                  token_limit: event.token_limit,
                },
            );
            break;
          case 'error':
            finished = true;
            setProblem(event.message);
            break;
        }
      }
      if (!finished) throw new ApiError(0, 'The connection was lost. Your chat was reloaded.');
    } catch (error) {
      if (active() && !isAbort(error) && !(error instanceof SignedOut)) {
        setProblem((error as Error).message);
      }
    } finally {
      if (active()) {
        running.current = null;
        setDraft(null);
        setPendingText(null);
        // After a refused retry or a lost connection, the server knows what the chat looks like.
        if (run.chatId && ((action === 'retry' && !accepted) || (accepted && !finished))) {
          chatApi.get(run.chatId).then(setChat, () => undefined);
        }
      }
    }
    return accepted;
  };

  const stop = async () => {
    const run = running.current;
    if (!run) return;
    try {
      if (!run.chatId) throw new Error('nothing to stop on the server yet');
      await chatApi.stop(run.chatId);
    } catch {
      run.abort.abort();
    }
  };

  const refreshPage = async () => {
    if (!chat || !tab) return;
    setProblem('');
    try {
      setSnapshot(await savePage(chat.id, await capturePage(tab)));
    } catch (error) {
      setProblem((error as Error).message);
    }
  };

  const findQuote = async (citation: Citation): Promise<string | null> => {
    if (!chat || !tab || !samePage(tab.url, chat.page_url))
      return 'Open the page in this tab first.';
    try {
      return (await showQuote(tab, citation.quote)) ? null : "This passage isn't on the page now.";
    } catch (error) {
      return (error as Error).message;
    }
  };

  const deleteChat = async (id: string) => {
    if (chat?.id === id) newChat();
    await chatApi.delete(id);
    await deletePage(id);
  };

  const renamed = (id: string, title: string) =>
    setChat((open) => (open?.id === id ? { ...open, title } : open));

  return {
    chat,
    snapshot,
    draft,
    pendingText,
    problem,
    busy: draft !== null,
    ask,
    stop,
    newChat,
    openChat,
    refreshPage,
    findQuote,
    deleteChat,
    renamed,
  };
}

function upsert(messages: Message[], message: Message): Message[] {
  return [...messages.filter((other) => other.id !== message.id), message].sort(
    (a, b) => a.id - b.id,
  );
}

function withoutLastAnswer(messages: Message[]): Message[] {
  return messages.at(-1)?.role === 'assistant' ? messages.slice(0, -1) : messages;
}
